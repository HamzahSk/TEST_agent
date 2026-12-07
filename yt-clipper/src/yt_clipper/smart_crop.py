"""CPU Haar face + HOG person tracking with dead-zone and EMA virtual pan."""
import cv2


def smooth(previous, target, alpha=.25, dead_zone=.015):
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
            cx, cy = smooth(cx,tx), smooth(cy,ty)
            points.append((t-start,cx,cy))
            t += interval
    finally:
        cap.release()
    return points


def expression(points, axis):
    """Piecewise linear interpolation, evaluated per video frame by FFmpeg."""
    if not points:
        return '0.5'
    result = str(points[-1][axis])
    for left, right in reversed(list(zip(points,points[1:]))):
        t, value = left[0], left[axis]
        slope = (right[axis]-value)/(right[0]-t)
        result = f'if(lt(t,{right[0]:.3f}),{value:.6f}+({slope:.6f})*(t-{t:.3f}),{result})'
    return result
