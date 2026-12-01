from collections import Counter, deque

from PIL import ImageFilter


def find_gaps(profile, count):
    pitch = len(profile) / count
    radius = max(1, round(pitch * .035))
    penalty = max(profile) * .08
    edges = [0]
    for index in range(1, count):
        expected = index * pitch
        candidates = range(max(radius, round(expected - pitch * .32)),
                           min(len(profile) - radius, round(expected + pitch * .32) + 1))
        edge = min(candidates, key=lambda i: (
            sum(profile[i-radius:i+radius+1]) / (2 * radius + 1)
            + penalty * abs(i - expected) / pitch
        ))
        edges.append(edge)
    return edges + [len(profile)]


def suggest_regions(image, columns, rows):
    width, height = image.size
    gray = image.convert('L').filter(ImageFilter.GaussianBlur(.65)).tobytes()
    strong = [value >= 135 for value in gray]
    x_edges = find_gaps([sum(strong[x::width]) for x in range(width)], columns)
    owners = [0] * len(gray)
    cells = []
    for left, right in reversed(list(zip(x_edges, x_edges[1:]))):
        profile = [sum(strong[y*width+left:y*width+right]) for y in range(height)]
        y_edges = find_gaps(profile, rows)
        for top, bottom in zip(y_edges, y_edges[1:]):
            index = len(cells)
            eligible = sum(profile[top:bottom]) >= (right-left)*(bottom-top)*.025
            cells.append(((left,top,right,bottom),eligible))
            for y in range(top,bottom):
                owners[y*width+left:y*width+right] = [index]*(right-left)

    # Continue through faint pixels connected to bright ink. Assign each whole
    # component to its dominant cell so a thin protruding stroke survives.
    remaining = bytearray(value >= 99 for value in gray)
    bounds = {}
    for start, pixel in enumerate(remaining):
        if not pixel:
            continue
        remaining[start] = 0
        queue = deque([start])
        votes = Counter()
        x1,y1,x2,y2 = width,height,0,0
        while queue:
            index = queue.popleft()
            y,x = divmod(index,width)
            x1,y1,x2,y2 = min(x1,x),min(y1,y),max(x2,x+1),max(y2,y+1)
            if strong[index]:
                votes[owners[index]] += 1
            for ny in range(max(0,y-1),min(height,y+2)):
                for nx in range(max(0,x-1),min(width,x+2)):
                    neighbor = ny*width+nx
                    if remaining[neighbor]:
                        remaining[neighbor] = 0
                        queue.append(neighbor)
        if not votes:
            continue
        owner, support = votes.most_common(1)[0]
        (left,top,right,bottom), eligible = cells[owner]
        if not eligible or support < max(2, round((right-left)*(bottom-top)*.001)):
            continue
        pad_x = max(3, round((right-left)*.06))
        pad_y = max(3, round((bottom-top)*.06))
        limit_x = round((right-left)*.25)
        limit_y = round((bottom-top)*.25)
        box = (max(0,left-limit_x,x1-pad_x),max(0,top-limit_y,y1-pad_y),
               min(width,right+limit_x,x2+pad_x),min(height,bottom+limit_y,y2+pad_y))
        previous = bounds.get(owner)
        if previous:
            box = (min(box[0],previous[0]),min(box[1],previous[1]),
                   max(box[2],previous[2]),max(box[3],previous[3]))
        bounds[owner] = box
    return [bounds[index] for index in sorted(bounds)]
