# @ImageJ ij
from ij import IJ
from ij.plugin.filter import ParticleAnalyzer
from ij.measure import ResultsTable

# サンプル画像を開く
image = IJ.openImage("C:\\Users\\chibi\\Desktop\\ImageJ\\images\\Emboss.tif")
image.show()

# 画像の二値化
IJ.setAutoThreshold(image, "Default dark")
IJ.run(image, "Convert to Mask", "")

# ノイズ除去
IJ.run(image, "Median...", "radius=1.5")

# 画像の反転
IJ.run(image, "Invert", "")

# 粒子解析（コロニー）をカウント
min_size = 50 # 最小サイズを指定。
max_size = 1000 # 最大サイズを指定。
results = ResultsTable()
pa = ParticleAnalyzer(ParticleAnalyzer.SHOW_OUTLINES + ParticleAnalyzer.INCLUDE_HOLES, 0, results, min_size, max_size)
pa.analyze(image)

# 結果の表示(必要ならコメント解除)
# colony_count = results.getCounter()
# IJ.log("Number of colonies: " + str(colony_count))