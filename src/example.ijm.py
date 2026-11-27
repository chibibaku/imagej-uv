# @ImageJ ij
from ij import IJ
from ij.measure import ResultsTable
from ij.plugin.filter import ParticleAnalyzer
image = IJ.openImage("C:\\Users\\chibi\\Downloads\\20250707 mc x20_02_CH2.tif")
image.show()
# 画像を8-bit グレースケールに変換して二値化
#IJ.run(image, "8-bit", "")
#IJ.run(image, "Gaussian Blur...", "sigma=2") # ノイズの除去
#IJ.run(image, "Auto Threshold", "method=Otsu white")
IJ.run(image, "Set Scale...", "distance=470 known=100 unit=µm")
#IJ.run(image, "Convert to Mask", "")


# オブジェクトの検出とカウント
table = ResultsTable()
pa = ParticleAnalyzer(ParticleAnalyzer.SHOW_RESULTS, ParticleAnalyzer.AREA + ParticleAnalyzer.FERET, table, 0, float('inf'), 0.0, 1.0)
pa.analyze(image)
# 検出されたオブジェクトの数
print("Number of objects detected: " + str(table.getCounter()))
# オブジェクトの特性の計測
for i in range(table.getCounter()): # 例として、オブジェクトの最大径（フェレ径）を取得
	feret = table.getValue("Feret", i)
	print("objects " + str(i+1) + " Max diameter: " + str(feret) + " um")