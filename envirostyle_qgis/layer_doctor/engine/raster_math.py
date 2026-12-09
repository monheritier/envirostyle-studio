"""Pure-Python 4-connected components of potentially enclosed NoData cells."""
from collections import deque


def enclosed_nodata(mask, limit=20, min_cells=2):
    """mask[r][c]=True marks NoData. Regions touching outer border are ignored.

    Returns bounding rectangles (row0, col0, row1, col1, n_cells), inclusive.
    This is based on a *downsampled* overview, not a pixel-perfect raster validation.
    """
    height = len(mask)
    width = len(mask[0]) if height else 0
    if not width or any(len(row) != width for row in mask):
        return []
    visited, components = set(), []
    for r in range(height):
        for c in range(width):
            if not mask[r][c] or (r, c) in visited:
                continue
            queue = deque([(r, c)])
            visited.add((r, c))
            row_min = row_max = r
            col_min = col_max = c
            touches_border = False
            count = 0
            while queue:
                y, x = queue.popleft()
                count += 1
                row_min, row_max = min(row_min, y), max(row_max, y)
                col_min, col_max = min(col_min, x), max(col_max, x)
                touches_border |= y in (0, height - 1) or x in (0, width - 1)
                for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                    if 0 <= ny < height and 0 <= nx < width and mask[ny][nx] and (ny, nx) not in visited:
                        visited.add((ny, nx))
                        queue.append((ny, nx))
            if not touches_border and count >= min_cells:
                components.append((row_min, col_min, row_max, col_max, count))
                if len(components) >= limit:
                    return components
    return components
