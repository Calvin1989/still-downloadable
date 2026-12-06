# 照 torchvision mnist.py 缩写：地址由镜像目录 + 文件名拼出
class FakeMirror:
    mirrors = ["https://ossci-datasets.s3.amazonaws.com/mnist/"]
    resources = [("train-images-idx3-ubyte.gz", "f68b3c2dcbeaaa9fbdd348bbdeb94873")]

    def url_for(self, split):
        return f"https://example.org/data/{split}.zip"
