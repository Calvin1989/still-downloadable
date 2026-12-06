# 照 torchvision celeba.py 缩写
from .utils import download_file_from_google_drive


class FakeGdrive:
    file_list = [
        ("0B7EVK8r0v71pZjFTYXZWM3FlRnM", "00d2c5bc6d35e252742224ab0c1e8fcb", "img_align_celeba.zip"),
        ("1_ee_0u7vcNLOfNLegJRHmolfH5ICW-XS", "32bd1bd63d3c78cd57e08160ec5ed1e2", "identity_CelebA.txt"),
    ]

    def download(self):
        for file_id, md5, filename in self.file_list:
            download_file_from_google_drive(file_id, self.root, filename, md5)
