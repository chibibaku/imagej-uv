# @ImageJ ij
from ij import IJ, ImagePlus
from ij.process import FloatProcessor, ByteProcessor
from ij.plugin.filter import Convolver
from array import array as pyarray
import math

# ===== パラメータ設定 =====
AZIMUTH   = math.radians(30)   # 光源方位角（° → rad）
ELEVATION = math.radians(45)   # 光源仰角（° → rad）
DEPTH     = 3.0                  # 浮き彫りの深さ (1~5あたり)

# ===== 画像読み込み =====
image = IJ.openImage("ファイルパス")
image.show()

# スケール設定（µm）←書いた本人もよく分かってないから聞かないで
IJ.run(image, "Set Scale...", "distance=470 known=100 unit=µm")

# ===== エンボス用カーネル生成 =====
lx = math.cos(AZIMUTH) * math.cos(ELEVATION)
ly = math.sin(AZIMUTH) * math.cos(ELEVATION)
lz = math.sin(ELEVATION)

kernel = [
    -lx - ly,   -ly,   lx - ly,
    -lx,         0,    lx,
    -lx + ly,    ly,   lx + ly
]

# DEPTH調整
kernel = [k * DEPTH / 1000 for k in kernel]

# ===== エンボス適用 =====
ip = image.getProcessor().convertToFloat()  # Floatに変換
conv = Convolver()
conv.convolve(ip, kernel, 3, 3)

pixels = ip.getPixels()
offset = 128
out_pixels = [max(0, min(255, int(p + offset))) for p in pixels]

# ByteProcessor に格納
result_ip = ByteProcessor(ip.width, ip.height, pyarray('B', out_pixels), None)
result_image = ImagePlus("Emboss", result_ip)
result_image.show()

# 白黒表示に変更
IJ.run(result_image, "Grays", "")
