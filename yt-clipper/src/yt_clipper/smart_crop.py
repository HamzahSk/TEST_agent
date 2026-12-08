"""Scene-aware hybrid framing with conservative face locking and cut resets."""
import cv2


def smooth(previous, target, alpha=.25, dead_zone=.045):
    return previous if abs(target-previous) < dead_zone else previous+alpha*(target-previous)


def crop_box(width, height, ratio, cx=.5, cy=.5):
    w, h = (height*ratio, height) if width/height > ratio else (width, width/ratio)
    return (round(max(0,min(width-w,cx*width-w/2))),
            round(max(0,min(height-h,cy*height-h*.4))), round(w)//2*2, round(h)//2*2)


def subject_center(boxes, width, height):
    boxes = sorted(boxes, key=lambda b: b[2]*b[3], reverse=True)[:2]
    if not boxes:
        return .5, .5
    return (sum((b[0]+b[2]/2)/width for b in boxes)/len(boxes),
            sum((b[1]+b[3]/2)/height for b in boxes)/len(boxes))


def scene_cut(previous, frame):
    """Histogram plus spatial difference rejects small local object motion."""
    if previous is None:
        return False
    import numpy as np
    a = cv2.resize(previous, (64, 36))
    b = cv2.resize(frame, (64, 36))
    ha = cv2.calcHist([a], [0, 1, 2], None, [8]*3, [0, 256]*3)
    hb = cv2.calcHist([b], [0, 1, 2], None, [8]*3, [0, 256]*3)
    cv2.normalize(ha, ha)
    cv2.normalize(hb, hb)
    return (cv2.compareHist(ha, hb, cv2.HISTCMP_BHATTACHARYYA) > .55
            and float(np.abs(a.astype(float)-b.astype(float)).mean()) > 30)


class FramingState:
    """Require three stable observations; cuts and lost faces reset immediately."""
    def __init__(self):
        self.cx = self.cy = .5
        self.last = None
        self.streak = 0

    def update(self, boxes, width, height, cut=False):
        if cut:
            self.cx = self.cy = .5
            self.last = None
            self.streak = 0
        boxes = sorted(boxes, key=lambda b: b[2]*b[3], reverse=True)
        dominant = (boxes and boxes[0][2]/width >= .09
                    and boxes[0][3]/height >= .12
                    and (len(boxes) == 1 or boxes[0][2]*boxes[0][3] > 2*boxes[1][2]*boxes[1][3]))
        if not dominant:
            self.streak = 0
            self.last = None
            return .5, .5, 'blur-pad'
        x,y,w,h = boxes[0]
        target = ((x+w/2)/width, (y+h*.38)/height)
        stable = self.last and max(abs(target[i]-self.last[i]) for i in (0,1)) < .12
        self.streak = self.streak+1 if stable else 1
        self.last = target
        if self.streak < 3:
            return .5, .5, 'blur-pad'
        if self.streak == 3:
            self.cx, self.cy = target
        else:
            self.cx = smooth(self.cx, target[0], .12, .08)
            self.cy = smooth(self.cy, target[1], .12, .06)
        return self.cx, self.cy, 'face-lock'


def track(source, start, end, interval=.25):
    cap = cv2.VideoCapture(str(source))
    detector = cv2.CascadeClassifier(cv2.data.haarcascades+'haarcascade_frontalface_default.xml')
    points, previous, state = [], None, FramingState()
    try:
        t = start
        while t < end:
            cap.set(cv2.CAP_PROP_POS_MSEC, t*1000)
            ok, frame = cap.read()
            if not ok:
                break
            height, width = frame.shape[:2]
            small = cv2.resize(frame, (640, max(64, round(height*640/width))))
            cut = scene_cut(previous, small)
            # Five Haar neighbours provide conservative confidence; no HOG fallback
            # that could mistake moving diagrams for a dominant presenter.
            boxes = detector.detectMultiScale(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), 1.1, 5)
            cx, cy, mode = state.update(list(boxes), small.shape[1], small.shape[0], cut)
            points.append((t-start, cx, cy, mode, cut))
            previous = small
            t += interval
    finally:
        cap.release()
    return points


def step_expression(points, axis):
    """Hold coordinates until the next observation, never pan across a cut."""
    points = list(points)
    if len(points) > 40:
        step = (len(points) - 1) / 39
        points = [points[round(i * step)] for i in range(40)]
    terms = []
    for i, point in enumerate(points):
        end = points[i+1][0] if i+1 < len(points) else 1e9
        value = float(point[axis])
        if value:
            terms.append(f'{value:.6f}*gte(t,{point[0]:.6f})*lt(t,{end:.6f})')
    return '+'.join(terms) or '0'


def expression(points, axis):
    """Bounded-depth piecewise interpolation (at most 40 control points)."""
    import math
    clean = {float(p[0]): min(1., max(0., float(p[axis]))) for p in points
             if math.isfinite(float(p[0])) and math.isfinite(float(p[axis]))}
    samples = sorted(clean.items())
    if not samples:
        return '0.5'
    if len(samples) > 40:
        # Preserve endpoints and strongest deviations from the linear trajectory.
        keep = {0, len(samples)-1}
        while len(keep) < 40:
            best = (-1, None)
            ordered = sorted(keep)
            for a,b in zip(ordered, ordered[1:]):
                t0,v0 = samples[a]
                t1,v1 = samples[b]
                for k in range(a+1,b):
                    t,v = samples[k]
                    error = abs(v-(v0+(v1-v0)*(t-t0)/(t1-t0)))
                    if error > best[0]:
                        best = (error,k)
            if best[1] is None:
                break
            keep.add(best[1])
        samples = [samples[k] for k in sorted(keep)]
    result = f'{samples[-1][1]:.6f}'
    for (t,value),(right,target) in reversed(list(zip(samples,samples[1:]))):
        slope = (target-value)/(right-t)
        result = f'if(lt(t,{right:.6f}),{value:.6f}+({slope:.6f})*max(0,t-{t:.6f}),{result})'
    return result
