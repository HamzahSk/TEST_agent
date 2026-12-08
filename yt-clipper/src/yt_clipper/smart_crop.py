"""CPU Haar face + HOG person tracking with dead-zone and EMA virtual pan."""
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


def track(source, start, end, interval=.5):
    cap = cv2.VideoCapture(str(source))
    detector = cv2.CascadeClassifier(cv2.data.haarcascades+'haarcascade_frontalface_default.xml')
    hog = cv2.HOGDescriptor()
    hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())
    points, cx, cy = [], .5, .5
    try:
        t = start
        while t < end:
            cap.set(cv2.CAP_PROP_POS_MSEC,t*1000)
            ok, frame = cap.read()
            if not ok:
                break
            height, width = frame.shape[:2]
            small = cv2.resize(frame,(640,max(128,round(height*640/width))))
            boxes = list(detector.detectMultiScale(cv2.cvtColor(small,cv2.COLOR_BGR2GRAY),1.1,4))
            if not boxes:
                people, _ = hog.detectMultiScale(small,winStride=(8,8))
                boxes = list(people)
            tx, ty = subject_center(boxes,small.shape[1],small.shape[0])
            if not boxes:
                tx, ty = cx, cy
            elif len(boxes):
                # Face center approximates eyes; person fallback uses upper torso.
                box = max(boxes, key=lambda b: b[2]*b[3])
                ty = (box[1] + box[3]*.38) / small.shape[0]
            cx, cy = smooth(cx,tx), smooth(cy,ty)
            points.append((t-start,cx,cy))
            t += interval
    finally:
        cap.release()
    return points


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
