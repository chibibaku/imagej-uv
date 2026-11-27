# Fiji外でImageJ2を使うためのスクリプト
# https://deepwiki.com/search/imageplusfloatprocessor_54d2836f-1983-4574-b01d-2c5829f5010d
# ===
import imagej
import scyjava as sj  

# ImageJ2のゲートウェイを作成
print("ImageJ2のゲートウェイの初期化")
ij = imagej.init(mode='interactive')

# IJ, ImagePlus、FloatProcessor、ByteProcessor、Convolverにアクセス
print("ImageJ2のプラグイン")
IJ = sj.jimport('ij.IJ')
ImagePlus = sj.jimport('ij.ImagePlus')
FloatProcessor = sj.jimport('ij.process.FloatProcessor')
ByteProcessor = sj.jimport('ij.process.ByteProcessor')
Convolver = sj.jimport('ij.plugin.filter.Convolver')

# ===

# Fijiがあればこんな面倒なことはしなくても...
# ===
# @ImageJ ij
# from ij import IJ, ImagePlus
# from ij.process import FloatProcessor, ByteProcessor
# from ij.plugin.filter import Convolver
# ===

print("ImageJ2の初期化が完了しました。")

from array import array as pyarray
import math

# ===== 画像読み込み =====
image = IJ.openImage("images/20250707 mc x20_02_CH2.tif")
image.show()
IJ.run(image, "Set Scale...", "distance=470 known=100 unit=µm")

# グローバル参照
result_image = None

def apply_emboss(azimuth_deg, elevation_deg, depth):
    global result_image
    
    # ラジアン変換
    azimuth = math.radians(azimuth_deg)
    elevation = math.radians(elevation_deg)

    # 光源ベクトル
    lx = math.cos(azimuth) * math.cos(elevation)
    ly = math.sin(azimuth) * math.cos(elevation)
    lz = math.sin(elevation)

    # カーネル生成
    kernel = [
        -lx - ly,   -ly,   lx - ly,
        -lx,        0,     lx,
        -lx + ly,   ly,    lx + ly
    ]
    kernel = [k * depth for k in kernel]

    # 元画像コピー
    ip = image.getProcessor().duplicate().convertToFloat()

    # 畳み込み
    conv = Convolver()
    conv.convolve(ip, kernel, 3, 3)
    
    # 正規化
    pixels = list(ip.getPixels())  # convert to Python list
    min_v, max_v = min(pixels), max(pixels)
    if max_v == min_v:
        out_pixels = [0] * len(pixels)
    else:
        out_pixels = [int(round(255 * (p - min_v) / (max_v - min_v))) for p in pixels]
    out_pixels = [max(0, min(255, v)) for v in out_pixels]  # clamp 0..255

    # 出力（ImageJ API の getWidth/getHeight を使う）
    result_ip = ByteProcessor(ip.getWidth(), ip.getHeight(), pyarray('B', out_pixels), None)
    result_image = ImagePlus("Emboss", result_ip)
    result_image.show()
    IJ.run(result_image, "Grays", "")

# ===== Tkinter GUI =====
class gui():
    def __init__(self):    
        # Tkinterの初期化
        try:
            import tkinter as tk
            self.tk = tk
            self.root = self.tk.Tk()
            self.root.geometry("280x230")
        except ImportError:
            print("Tkinterがインポートできません。GUIは使用できません。")
            return

    def init_window(self):
        self.root.title("Emboss Parameters")

        # スライダー
        self.azimuth_slider = self.tk.Scale(self.root, from_=0, to=360, orient="horizontal", label="Azimuth (°)")
        self.azimuth_slider.set(30)
        self.azimuth_slider.pack(fill="x")

        self.elevation_slider = self.tk.Scale(self.root, from_=0, to=90, orient="horizontal", label="Elevation (°)")
        self.elevation_slider.set(45)
        self.elevation_slider.pack(fill="x")

        self.depth_slider = self.tk.Scale(self.root, from_=1, to=50, orient="horizontal", label="Depth")
        self.depth_slider.set(20)
        self.depth_slider.pack(fill="x")

        apply_btn = self.tk.Button(self.root, text="反映", command=self.on_apply)
        apply_btn.pack(pady=10)

    # 反映ボタン
    def on_apply(self):
        apply_emboss(self.azimuth_slider.get(), self.elevation_slider.get(), self.depth_slider.get())

    def run(self):
        self.root.mainloop()

gui = gui()
gui.init_window()
gui.run()