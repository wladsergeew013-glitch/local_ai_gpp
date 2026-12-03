"""X11 portrait with a premultiplied-alpha visual and a shaped Tk speech panel."""

import re

from PIL import Image, ImageDraw
from Xlib import X, Xatom, display
from Xlib.ext import shape

from workspace.app.portrait_image import portrait_image


def mask_rectangles(mask, threshold, x=0, y=0):
    width, height = mask.size
    pixels = mask.point([0] * threshold + [255] * (256 - threshold)).tobytes()
    for row in range(height):
        for run in re.finditer(rb"\xff+", pixels[row * width:(row + 1) * width]):
            yield x + run.start(), y + row, run.end() - run.start(), 1


def set_shape(window, kind, rectangles):
    window.shape_rectangles(shape.SO.Set, kind, X.Unsorted, 0, 0, rectangles)


class PortraitWindow:
    def __init__(self, tk_root, size, on_input):
        self.display = display.Display()
        self.window = None
        try:
            screen = self.display.screen()
            if not self.display.has_extension("SHAPE"):
                raise RuntimeError("The X11 Shape extension is required")
            visual = next(
                visual.visual_id for depth in screen.allowed_depths if depth.depth == 32
                for visual in depth.visuals
                if (visual.red_mask, visual.green_mask, visual.blue_mask) == (0xff0000, 0xff00, 0xff)
            )
            root = screen.root
            colormap = root.create_colormap(visual, X.AllocNone)
            self.window = root.create_window(
                0, 0, *size, 0, 32, X.InputOutput, visual,
                colormap=colormap, background_pixel=0, border_pixel=0, override_redirect=True,
                event_mask=X.ExposureMask | X.ButtonPressMask | X.ButtonReleaseMask | X.Button1MotionMask,
            )
            self.window.set_wm_name("Local AI Workspace Portrait")
            self.gc = self.window.create_gc()
            tk_root.update_idletasks()
            tk_window = self.display.create_resource_object("window", tk_root.winfo_id())
            self.panel = tk_window.query_tree().parent
            # This override-redirect surface has its own outline. Keep the
            # compositor from shadowing the full rectangle around both widgets.
            self.panel.change_property(
                self.display.intern_atom("_NET_WM_WINDOW_TYPE"), Xatom.ATOM, 32,
                [self.display.intern_atom("_NET_WM_WINDOW_TYPE_DND")],
            )
            self.composited = bool(self.display.get_selection_owner(
                self.display.intern_atom(f"_NET_WM_CM_S{self.display.get_default_screen()}")
            ))
            self.size, self.on_input = size, on_input
            self.xy = self.pixels = None
            self.visible = self.raise_pending = False
            self.panel_layout = None
            set_shape(self.panel, shape.SK.Bounding, [])
            self.display.sync()
        except BaseException:
            self.close()
            raise

    def set_panel(self, layout):
        if layout == self.panel_layout:
            return
        self.panel_layout = layout
        rectangles = []
        if layout:
            panel, points = layout
            rectangles.append(panel)
            x, y = min(points[::2]), min(points[1::2])
            pointer = Image.new("L", (max(points[::2]) - x + 1, max(points[1::2]) - y + 1))
            relative = [(px - x, py - y) for px, py in zip(points[::2], points[1::2])]
            ImageDraw.Draw(pointer).polygon(relative, fill=255)
            rectangles.extend(mask_rectangles(pointer, 1, x, y))
        set_shape(self.panel, shape.SK.Bounding, rectangles)
        self.raise_pending = True
        self.display.flush()

    def paint(self, frame, badge=None):
        image = portrait_image(self.size, frame, badge)
        alpha = image.getchannel("A")
        set_shape(self.window, shape.SK.Input, list(mask_rectangles(alpha, 32)))
        if not self.composited:
            set_shape(self.window, shape.SK.Bounding, list(mask_rectangles(alpha, 128)))
        self.pixels = image.convert("RGBa").tobytes("raw", "BGRa")
        if self.display.display.info.image_byte_order == X.MSBFirst:
            from array import array

            pixels = array("I", self.pixels)
            pixels.byteswap()
            self.pixels = pixels.tobytes()
        if self.visible:
            self._draw()
        self.display.flush()

    def _draw(self):
        if self.pixels is not None:
            self.window.put_image(self.gc, 0, 0, *self.size, X.ZPixmap, 32, 0, self.pixels)

    def sync(self, xy, mapped):
        visible = bool(mapped and self.pixels is not None)
        if xy != self.xy or self.raise_pending:
            self.window.configure(x=xy[0], y=xy[1], stack_mode=X.Above)
            self.xy, self.raise_pending = xy, False
        if visible != self.visible:
            if visible:
                self.window.map()
                self.window.configure(stack_mode=X.Above)
                self._draw()
            else:
                self.window.unmap()
            self.visible = visible
        self.display.flush()

    def poll_input(self):
        while self.display.pending_events():
            event = self.display.next_event()
            if event.type == X.Expose:
                self._draw()
                continue
            if event.type == X.MotionNotify:
                name = "portrait_move"
            elif event.detail == 1:
                name = "portrait_press" if event.type == X.ButtonPress else "portrait_release"
            elif event.detail == 3 and event.type == X.ButtonRelease:
                name = "portrait_menu"
            else:
                continue
            self.on_input(name, (event.root_x, event.root_y))
        self.display.flush()

    def close(self):
        if self.display is not None:
            # Closing the connection releases the window, colormap and GC.
            self.display.close()
            self.display = None
