"""
小索 BongoCat 模型 — 画完图一键替换脚本
Master 在 solavie-paint/ 里改好图后，运行这个脚本即可同步回 solavie-bongocat/
"""

import shutil, os

WORK = os.path.dirname(os.path.abspath(__file__))
PAINT = os.path.join(WORK, "solavie-paint")
SRC = os.path.join(WORK, "solavie-bongocat")

maps = {
    "01-纹理-本体-2048x2048.png":         "Bunny.2048/texture_00.png",
    "02-背景-桌面布局-612x354.png":       "resources/background.png",
    "03-封面-模型列表缩略图.png":          "resources/cover.png",
    "04-按键-Num1-手型和键盘高光.png":    "resources/left-keys/Num1.png",
    "05-按键-Num2-手型和键盘高光.png":    "resources/left-keys/Num2.png",
    "06-按键-Num3-手型和键盘高光.png":    "resources/left-keys/Num3.png",
    "07-按键-Num4-手型和键盘高光.png":    "resources/left-keys/Num4.png",
    "08-按键-Num5-手型和键盘高光.png":    "resources/left-keys/Num5.png",
    "09-按键-Num6-手型和键盘高光.png":    "resources/left-keys/Num6.png",
    "10-按键-Num7-手型和键盘高光.png":    "resources/left-keys/Num7.png",
    "11-按键-KeyQ-手型和键盘高光.png":    "resources/left-keys/KeyQ.png",
    "12-按键-KeyW-手型和键盘高光.png":    "resources/left-keys/KeyW.png",
    "13-按键-KeyE-手型和键盘高光.png":    "resources/left-keys/KeyE.png",
    "14-按键-KeyR-手型和键盘高光.png":    "resources/left-keys/KeyR.png",
    "15-按键-KeyA-手型和键盘高光.png":    "resources/left-keys/KeyA.png",
    "16-按键-KeyS-手型和键盘高光.png":    "resources/left-keys/KeyS.png",
    "17-按键-KeyD-手型和键盘高光.png":    "resources/left-keys/KeyD.png",
    "18-按键-Return-手型和键盘高光.png":  "resources/left-keys/Return.png",
}

for paint_name, target in maps.items():
    src = os.path.join(PAINT, paint_name)
    dst = os.path.join(SRC, target)
    if os.path.exists(src):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
        print(f"✅ {paint_name}")
        print(f"   → {target}")
    else:
        print(f"⚠️  跳过（未找到）: {paint_name}")

print(f"\n🎉 替换完成！拖 solavie-bongocat/ 到 BongoCat 设置即可")
