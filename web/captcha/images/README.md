# 验证码图片资源目录

此目录用于存放自定义验证码所需的真实图片。

## 目录结构

```
images/
├── puzzle/          # 拼图验证码图片
│   ├── image1.jpg
│   ├── image2.png
│   └── ...
├── click/           # 点选验证码背景图 (预留)
├── slider/          # 滑块验证码背景图 (预留)
└── README.md
```

## 图片要求

### 拼图验证码 (puzzle/)
- **格式**: jpg, jpeg, png, webp
- **建议尺寸**: 300x180 像素或更大（会自动缩放裁剪）
- **内容建议**: 风景、物体、抽象图案等，避免纯色或过于简单的图片
- **数量**: 建议至少 10 张以上，增加随机性

## 使用方法

1. 将图片放入对应目录
2. 在代码中指定目录路径：

```python
from web.captcha import PuzzleRealCaptcha

# 方式1: 指定目录（自动扫描）
captcha = PuzzleRealCaptcha(
    image_dir="web/captcha/images/puzzle",
    width=300,
    height=180
)

# 方式2: 直接指定图片列表
captcha = PuzzleRealCaptcha(
    image_paths=[
        "path/to/image1.jpg",
        "path/to/image2.png"
    ]
)

# 方式3: 两者结合
captcha = PuzzleRealCaptcha(
    image_dir="web/captcha/images/puzzle",
    image_paths=["extra/special_image.jpg"]
)
```

## 示例图片来源

可以从以下网站获取免费图片：
- [Unsplash](https://unsplash.com/) - 免费高质量图片
- [Pexels](https://www.pexels.com/) - 免费图库
- [Pixabay](https://pixabay.com/) - 免费图片素材

**注意**: 请确保使用的图片符合相应的版权许可。
