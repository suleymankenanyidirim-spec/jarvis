"""Kamera iş parçacığı: el takibi + jest + yüz/duygu + masaüstü kontrolü.

HUD `CameraVision.snapshot()` ile son durumu (küçük önizleme karesi, el noktaları,
jest, duygu puanları) alır; önemli değişiklikler core.events'e olay olarak düşer:
  ("GESTURE", "kalp")  ("EMOTION", "mutlu")  ("CONTROL", True/False)
  ("CAMERA_ERROR", "mesaj")
"""
import json
import threading
import time
from pathlib import Path

from core import events
from vision import emotion as E
from vision import gestures as G
from vision.desktop_control import DesktopController

MODEL_DIR = Path(__file__).resolve().parent / "models"
PREVIEW_W = 480


def _data_file(name):
    try:
        from core.paths import data_path
        return data_path(name)
    except Exception:
        return Path(name)


class CameraVision:
    def __init__(self, camera_index=0, width=640, height=480, face_every=2,
                 desktop_control=True):
        self.camera_index = camera_index
        self.req_size = (width, height)
        self.face_every = max(1, int(face_every))
        self.controller = DesktopController() if desktop_control else None
        self.gest = G.Stabilizer(hold=5, cooldown=1.2)
        self.emo = E.EmotionSmoother()
        self._lock = threading.Lock()
        self._snap = {}
        self._thread = None
        self.running = False
        self.error = None
        self.fps = 0.0
        # v2.8.2: tüm vücut (geniş kamera modunda açılır) ve masaüstü kontrolünü geçici kapatma
        self.pose_enabled = False
        self.control_allowed = True
        self.posture = None
        self._posture_cand, self._posture_n = None, 0

    # ----------------------------------------------------------- yaşam döngüsü
    def start(self):
        if self.running:
            return
        self.running = True
        self.error = None
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self, timeout=3.0):
        self.running = False
        if self.controller and self.controller.active:
            self.controller.toggle(now=time.time() + 10)
        events.set_state(camera_on=False, control_mode=False)
        # MediaPipe çalışırken Python kapanırsa süreç asılı kalıyor: iş parçacığı
        # kamerayı ve modelleri kapatana kadar bekle.
        t = self._thread
        if t is not None and t.is_alive() and t is not threading.current_thread():
            t.join(timeout)

    def snapshot(self):
        with self._lock:
            return dict(self._snap)

    # ------------------------------------------------------------- iç işler
    def _models(self):
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions
        from mediapipe.tasks.python import vision as mpv

        def base(name):
            path = MODEL_DIR / name
            if not path.exists():
                raise FileNotFoundError(f"Model yok: {path} (KUR_KAMERA.bat çalıştır)")
            # Yolu değil içeriği ver: Türkçe karakterli klasörlerde de çalışsın.
            return BaseOptions(model_asset_buffer=path.read_bytes())

        hands = mpv.HandLandmarker.create_from_options(mpv.HandLandmarkerOptions(
            base_options=base("hand_landmarker.task"), running_mode=mpv.RunningMode.VIDEO,
            num_hands=2, min_hand_detection_confidence=0.6,
            min_hand_presence_confidence=0.5, min_tracking_confidence=0.5))
        face = mpv.FaceLandmarker.create_from_options(mpv.FaceLandmarkerOptions(
            base_options=base("face_landmarker.task"), running_mode=mpv.RunningMode.VIDEO,
            num_faces=1, output_face_blendshapes=True))
        pose = None
        if (MODEL_DIR / "pose_landmarker_lite.task").exists():
            pose = mpv.PoseLandmarker.create_from_options(mpv.PoseLandmarkerOptions(
                base_options=base("pose_landmarker_lite.task"), running_mode=mpv.RunningMode.VIDEO,
                num_poses=1, min_pose_detection_confidence=0.5, min_tracking_confidence=0.5))
        return mp, hands, face, pose

    def _open(self, cv2):
        cap = None
        for api in (getattr(cv2, "CAP_DSHOW", 0), 0):
            cap = cv2.VideoCapture(self.camera_index, api) if api else cv2.VideoCapture(self.camera_index)
            if cap is not None and cap.isOpened():
                break
        if cap is None or not cap.isOpened():
            raise RuntimeError(f"Kamera açılamadı (index {self.camera_index}). "
                               "Windows Ayarlar → Gizlilik → Kamera iznini kontrol et.")
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.req_size[0])
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.req_size[1])
        return cap

    def _log_emotion(self, label):
        try:
            path = _data_file("duygu_gunlugu.jsonl")
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps({"t": time.strftime("%Y-%m-%d %H:%M:%S"), "duygu": label},
                                   ensure_ascii=False) + "\n")
        except Exception:
            pass

    def _update_posture(self, body, aspect, hold=6):
        """Duruşu kararlı hale getirir; yeni duruş başladıysa etiketini döndürür."""
        from vision.body import classify_pose
        label = classify_pose([(x * aspect, y, v) for x, y, v in body]) if body else None
        if label == self._posture_cand:
            self._posture_n += 1
        else:
            self._posture_cand, self._posture_n = label, 1
        if self._posture_n >= hold and label != self.posture:
            self.posture = label
            return label
        return None

    def _run(self):
        cap = hands_m = face_m = pose_m = None
        try:
            import cv2
            mp, hands_m, face_m, pose_m = self._models()
            cap = self._open(cv2)
            events.set_state(camera_on=True)
            last_ts = 0
            n = 0
            t_fps, n_fps = time.time(), 0
            face_bs, face_box = {}, None
            while self.running:
                ok, frame = cap.read()
                if not ok:
                    time.sleep(0.03)
                    continue
                frame = cv2.flip(frame, 1)                   # ayna: sağ elin ekranda sağda
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                h, w = rgb.shape[:2]
                ts = max(last_ts + 1, int(time.monotonic() * 1000))
                last_ts = ts
                image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

                hres = hands_m.detect_for_video(image, ts)
                hands = []
                for i, lms in enumerate(hres.hand_landmarks or []):
                    side = ""
                    try:
                        side = hres.handedness[i][0].category_name
                    except Exception:
                        pass
                    hands.append({"norm": [(lm.x, lm.y) for lm in lms], "side": side})

                if n % self.face_every == 0:
                    fres = face_m.detect_for_video(image, ts)
                    face_bs, face_box = {}, None
                    if fres.face_blendshapes:
                        face_bs = {c.category_name: c.score for c in fres.face_blendshapes[0]}
                    if fres.face_landmarks:
                        xs = [p.x for p in fres.face_landmarks[0]]
                        ys = [p.y for p in fres.face_landmarks[0]]
                        face_box = (min(xs), min(ys), max(xs), max(ys))
                body, posture_fired = None, None
                if self.pose_enabled and pose_m is not None:
                    pres = pose_m.detect_for_video(image, ts)
                    if pres.pose_landmarks:
                        body = [(lm.x, lm.y, getattr(lm, "visibility", 1.0) or 0.0)
                                for lm in pres.pose_landmarks[0]]
                    posture_fired = self._update_posture(body, w / float(h))
                n += 1

                now = time.time()
                if posture_fired:
                    events.publish("POSTURE", posture_fired)
                aspect = w / float(h)
                pts = [[(x * aspect, y) for x, y in hd["norm"]] for hd in hands]
                label, _ = G.classify(pts)
                fired = self.gest.update(label, now)
                if fired:
                    events.set_state(gesture=fired, gesture_at=now)
                    events.publish("GESTURE", fired)
                    if fired == "kare" and self.controller and self.control_allowed:
                        active = self.controller.toggle(now)
                        events.set_state(control_mode=active)
                        events.publish("CONTROL", active)

                if face_bs:
                    changed = self.emo.update(face_bs)
                    if changed:
                        events.set_state(emotion=E.LABELS.get(changed, changed).lower(), emotion_at=now)
                        events.publish("EMOTION", changed)
                        self._log_emotion(changed)
                    else:
                        events.set_state(emotion_at=now)

                action = None
                if self.controller and self.controller.active and not self.control_allowed:
                    self.controller.toggle(now + 10)
                    events.set_state(control_mode=False)
                    events.publish("CONTROL", False)
                if self.controller and self.controller.active and hands:
                    was_active = True
                    hand_gesture = G.classify_hand(pts[0])
                    try:
                        action = self.controller.update(hands[0]["norm"], hand_gesture, now)
                    except Exception as exc:          # FAILSAFE vb.
                        self.controller.active = False
                        action = f"durdu: {exc.__class__.__name__}"
                    if was_active and not self.controller.active:
                        events.set_state(control_mode=False)
                        events.publish("CONTROL", False)

                n_fps += 1
                if now - t_fps >= 1.0:
                    self.fps, n_fps, t_fps = n_fps / (now - t_fps), 0, now

                ph = int(PREVIEW_W * h / w)
                preview = cv2.resize(rgb, (PREVIEW_W, ph), interpolation=cv2.INTER_AREA)
                with self._lock:
                    self._snap = {
                        "frame": preview, "size": (w, h), "hands": hands,
                        "gesture": self.gest.current, "raw_gesture": label,
                        "emotion": self.emo.label,
                        "scores": dict(self.emo.avg or {}),
                        "face_box": face_box, "fps": self.fps,
                        "control": bool(self.controller and self.controller.active),
                        "control_action": action, "t": now,
                        "body": body, "posture": self.posture,
                    }
        except Exception as exc:
            self.error = str(exc)
            events.publish("CAMERA_ERROR", self.error)
            print("[KAMERA]", exc)
        finally:
            self.running = False
            events.set_state(camera_on=False, control_mode=False)
            for obj in (cap, hands_m, face_m, pose_m):
                try:
                    if obj is not None:
                        (obj.release if hasattr(obj, "release") else obj.close)()
                except Exception:
                    pass
