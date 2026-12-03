import importlib.util
import os
import sys
import unittest


@unittest.skipUnless(
    sys.platform == "linux" and os.environ.get("DISPLAY")
    and importlib.util.find_spec("Xlib") and importlib.util.find_spec("tkinter"),
    "X11 desktop",
)
class X11PortraitTest(unittest.TestCase):
    def test_alpha_pixels_and_speech_panel_shape(self):
        import tkinter as tk

        from PIL import Image
        from Xlib import X, Xatom
        from Xlib.ext import shape

        from workspace.app.x11_portrait import PortraitWindow

        root = tk.Tk()
        root.withdraw()
        root.overrideredirect(True)
        self.addCleanup(root.destroy)
        layer = PortraitWindow(root, (154, 210), self.fail)
        self.addCleanup(layer.close)
        window_type = layer.display.intern_atom("_NET_WM_WINDOW_TYPE")
        no_shadow = layer.display.intern_atom("_NET_WM_WINDOW_TYPE_DND")
        hint = layer.panel.get_full_property(window_type, Xatom.ATOM)
        self.assertEqual(list(hint.value), [no_shadow])

        frame = Image.new("RGBA", layer.size)
        frame.putpixel((20, 42), (220, 120, 40, 128))
        layer.paint(frame)
        [hit] = layer.window.shape_get_rectangles(shape.SK.Input).rectangles
        self.assertEqual((hit.x, hit.y, hit.width, hit.height), (20, 42, 1, 1))
        layer.sync((0, 0), True)
        pixels = layer.window.get_image(0, 0, *layer.size, X.ZPixmap, 0xffffffff).data
        offset = (42 * 154 + 20) * 4
        expected = bytes([20, 60, 110, 128])
        if layer.display.display.info.image_byte_order == X.MSBFirst:
            expected = expected[::-1]
        self.assertEqual(pixels[offset:offset + 4], expected)
        if layer.composited:
            self.assertEqual(pixels[:4], bytes(4))

        def contains(rectangles, x, y):
            return any(row.x <= x < row.x + row.width and row.y <= y < row.y + row.height
                       for row in rectangles)

        self.assertFalse(layer.panel.shape_get_rectangles(shape.SK.Bounding).rectangles)
        layer.set_panel(((0, 10, 40, 45), (39, 20, 62, 33, 39, 44)))
        rectangles = layer.panel.shape_get_rectangles(shape.SK.Bounding).rectangles
        self.assertTrue(contains(rectangles, 20, 20))
        self.assertTrue(contains(rectangles, 53, 33))
        self.assertFalse(contains(rectangles, 67, 25))
        layer.set_panel(None)
        self.assertFalse(layer.panel.shape_get_rectangles(shape.SK.Bounding).rectangles)
