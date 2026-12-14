# -*- coding: utf-8 -*-
from __future__ import annotations

"""
Auto Save Delay ・ Glyphs 3 调色板插件
------------------------------------------------------------------
用途：把 Glyphs 的「自动保存间隔」改成用户自定义的秒数（默认 300 秒 = 5 分钟）。

面板只有一行，从左到右依次是：
  [☑ 启用]  [ 300 ]  当前：10 分钟
    · 启用：勾选后每次启动 Glyphs 都会自动套用保存的间隔；不勾选则不动系统值。
    · 数值框：输入秒数（默认 300），按回车即刻生效（已去掉「应用」按钮）。
    · 当前：实时读取系统真正生效的间隔；满 1 分钟按分钟显示。

排版：
    · 复选框、数值框与右侧「当前」文字统一以同一条水平中线垂直居中。
    · 数值框与「当前」文字的字号均为 12pt。

实现接口：
  NSDocumentController.sharedDocumentController().autosavingDelay()        读当前值
  NSDocumentController.sharedDocumentController().setAutosavingDelay_(秒)  写新值

偏好持久化：Glyphs.defaults，键前缀 com.frankleng.AutoSaveDelay.*，独立保存。
"""

import objc
from AppKit import (
    NSView, NSMakeRect, NSViewWidthSizable, NSViewMinXMargin,
    NSTextField, NSButton, NSControlSizeSmall,
    NSFont, NSColor,
)
from GlyphsApp import Glyphs
from GlyphsApp.plugins import PalettePlugin

try:
    from AppKit import NSDocumentController
except Exception:
    # 理论上有；万一取不到，功能降级为「只提示、不生效」，不影响插件加载。
    NSDocumentController = None

# 复选框按钮类型常量（极老系统兜底为字面量 3 = 复选框）
try:
    from AppKit import NSButtonTypeSwitch as _NSButtonTypeSwitch
except Exception:
    try:
        from AppKit import NSSwitchButton as _NSButtonTypeSwitch
    except Exception:
        _NSButtonTypeSwitch = 3


# ---- 偏好键（本插件独立前缀） ----------------------------------------------
PREF_ENABLED = "com.frankleng.AutoSaveDelay.enabled"
PREF_DELAY = "com.frankleng.AutoSaveDelay.delay"

DEFAULT_DELAY = 300.0    # 默认 5 分钟
MIN_DELAY = 0.0          # 0 = 关闭周期自动保存（Cocoa 语义）
MAX_DELAY = 86400.0      # 上限 1 天，避免误输入超大值

# ---- 面板几何（单行布局） --------------------------------------------------
PAD_X = 8.0
ROW_H = 20.0
TOP_PAD = 8.0        # 顶部留白：标题与首行控件之间的间距
BOTTOM_PAD = 12.0    # 底部留白
PANEL_W = 300.0
PANEL_H = TOP_PAD + ROW_H + BOTTOM_PAD    # 40

FIELD_W = 44.0     # 数值框：约 3 个数字宽
GAP = 6.0          # 控件之间的小间距
STATUS_GAP = 14.0  # 数值框与右侧「当前」状态之间的额外间距
FONT_SIZE = 12.0   # 数值框与「当前」文字统一用 12pt
# 各控件宽度不再写死：复选框用 sizeToFit 按文案自适应；
# 复选框、数值框、状态文字统一以同一条水平中线垂直居中。


class AutoSaveDelayPlugin(PalettePlugin):
    """Glyphs 3 调色板插件：自定义自动保存间隔。"""

    # ==================================================== 面板构建
    @objc.python_method
    def settings(self):
        # 侧边栏面板标题：中文系统显示中文，其余系统走 Glyphs 的缺省（英文）
        self.name = Glyphs.localize({
            'en': 'Auto Save Delay',
            'zh': '自动保存间隔',
        })

        # 读取上次保存的偏好（重启插件后保留）
        self._enabled = self._read_pref_bool(PREF_ENABLED, False)
        self._delay = self._read_pref_float(PREF_DELAY, DEFAULT_DELAY)
        if not (MIN_DELAY <= self._delay <= MAX_DELAY):
            self._delay = DEFAULT_DELAY
        self._last_applied = None    # 最近一次由本插件写入系统的值

        self._view = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, PANEL_W, PANEL_H))
        self._view.setAutoresizingMask_(NSViewWidthSizable)

        self._build_ui()

        # 勾选了「启用」：加载插件时就套用一次，让「当前」立刻等于保存的间隔
        if self._enabled:
            if self._write_delay(self._delay):
                self._last_applied = self._delay

        self._refresh_status()

        # PalettePlugin 约定：面板视图交给 self.dialog，并声明固定高度
        self.dialog = self._view
        self.min = PANEL_H
        self.max = PANEL_H

    @objc.python_method
    def _build_ui(self):
        # 行中心线：复选框、数值框与状态文字以此垂直居中
        center_y = self._view.frame().size.height - TOP_PAD - ROW_H / 2.0
        x = PAD_X

        # ---- 「启用」复选框（本行其余控件的垂直对齐基准）----
        self.cb_enabled = NSButton.alloc().initWithFrame_(
            NSMakeRect(0, 0, 120.0, ROW_H))
        try:
            self.cb_enabled.setButtonType_(_NSButtonTypeSwitch)
        except Exception:
            try:
                self.cb_enabled.setButtonType_(3)
            except Exception:
                pass
        self.cb_enabled.setTitle_(Glyphs.localize({'en': 'Enable', 'zh': '启用'}))
        self.cb_enabled.setControlSize_(NSControlSizeSmall)
        # 复选框只保留对勾与文字，不画方框底、不画焦点环
        try:
            self.cb_enabled.setBordered_(False)
        except Exception:
            pass
        try:
            self.cb_enabled.setFocusRingType_(0)    # NSFocusRingTypeNone
        except Exception:
            pass
        self.cb_enabled.setState_(1 if self._enabled else 0)
        self.cb_enabled.setTarget_(self)
        self.cb_enabled.setAction_("enabledChanged:")
        try:
            self.cb_enabled.setToolTip_(Glyphs.localize({
                'en': 'Checked: the saved interval is applied automatically '
                      'each time Glyphs starts. Unchecked: apply it manually by '
                      'typing a value and pressing Return.',
                'zh': '勾选后，每次启动 Glyphs 都会自动套用保存的间隔；'
                      '不勾选则不自动套用，需要在数值框里输入秒数后按回车生效。'}))
        except Exception:
            pass
        self.cb_enabled.sizeToFit()
        cb_h = self.cb_enabled.frame().size.height
        self.cb_enabled.setFrameOrigin_((x, center_y - cb_h / 2.0))
        self._view.addSubview_(self.cb_enabled)
        x += self.cb_enabled.frame().size.width + GAP

        # ---- 数值输入框（单位：秒，约 3 个数字宽）----
        self.tf_delay = NSTextField.alloc().initWithFrame_(
            NSMakeRect(0, 0, FIELD_W, ROW_H))
        self.tf_delay.setStringValue_(self._format_delay(self._delay))
        self.tf_delay.setControlSize_(NSControlSizeSmall)
        self.tf_delay.setFont_(NSFont.systemFontOfSize_(FONT_SIZE))
        try:
            self.tf_delay.setAlignment_(1)      # NSTextAlignmentRight，数字右对齐
        except Exception:
            pass
        self.tf_delay.setTarget_(self)
        self.tf_delay.setAction_("delayFieldChanged:")   # 回车 = 生效
        try:
            self.tf_delay.setToolTip_(Glyphs.localize({
                'en': 'Autosave interval in seconds (300 = 5 min; 0 disables). '
                      'Press Return to apply.',
                'zh': '自动保存间隔，单位秒（300 = 5 分钟；0 = 关闭周期自动保存）。'
                      '按回车生效。'}))
        except Exception:
            pass
        field_h = self.tf_delay.frame().size.height
        # 与「启用」共用同一条水平中线，垂直居中
        self.tf_delay.setFrameOrigin_((x, center_y - field_h / 2.0))
        self._view.addSubview_(self.tf_delay)
        x += FIELD_W + STATUS_GAP       # 数值框与「当前」之间留出间距

        # ---- 只读状态：当前实际生效的间隔（与「启用」同中线居中）----
        status_w = PANEL_W - PAD_X - x
        if status_w < 40.0:
            status_w = 40.0
        self.lbl_status = NSTextField.alloc().initWithFrame_(
            NSMakeRect(0, 0, status_w, ROW_H))
        self.lbl_status.setStringValue_(" ")
        self.lbl_status.setFont_(NSFont.systemFontOfSize_(FONT_SIZE))
        self.lbl_status.setBezeled_(False)
        self.lbl_status.setDrawsBackground_(False)
        self.lbl_status.setEditable_(False)
        self.lbl_status.setSelectable_(False)
        try:
            self.lbl_status.setLineBreakMode_(4)   # NSLineBreakByTruncatingTail
        except Exception:
            pass
        try:
            self.lbl_status.setTextColor_(NSColor.secondaryLabelColor())
        except Exception:
            pass
        try:
            self.lbl_status.setToolTip_(Glyphs.localize({
                'en': 'The interval macOS actually uses right now.',
                'zh': '系统当前真正生效的自动保存间隔（等于宏面板里 '
                      'autosavingDelay() 的查询结果）。'}))
        except Exception:
            pass
        # 随面板变宽时向右伸展，不挤压前面的控件
        try:
            self.lbl_status.setAutoresizingMask_(
                NSViewWidthSizable | NSViewMinXMargin)
        except Exception:
            pass
        # 先按文字取自然高度，再把宽度设成剩余宽度；
        # 最后与「启用」、数值框共用同一条水平中线，垂直居中。
        self.lbl_status.sizeToFit()
        status_h = self.lbl_status.frame().size.height
        self.lbl_status.setFrameSize_((status_w, status_h))
        self.lbl_status.setFrameOrigin_((x, center_y - status_h / 2.0))
        self._view.addSubview_(self.lbl_status)
        self.lbl_status.setStringValue_("")

    # ==================================================== 启动钩子
    @objc.python_method
    def start(self):
        """插件随 Glyphs 启动时被调用。

        只有「启用」处于勾选状态时，才自动把保存的间隔套用上去；
        未勾选则什么都不做（可在面板里手动输入秒数后按回车生效）。
        """
        enabled = self._read_pref_bool(PREF_ENABLED, False)
        if not enabled:
            return
        delay = self._read_pref_float(PREF_DELAY, DEFAULT_DELAY)
        if not (MIN_DELAY <= delay <= MAX_DELAY):
            delay = DEFAULT_DELAY
        if self._write_delay(delay):
            self._last_applied = delay
            print("Auto Save Delay 已启用：自动保存间隔自动设为 %s 秒。"
                  % self._format_delay(delay))
            try:
                self._refresh_status()
            except Exception:
                pass
        else:
            print("Auto Save Delay：设置自动保存间隔失败（NSDocumentController 不可用）。")

    # ==================================================== 控件回调
    def enabledChanged_(self, sender):
        """「启用」复选框：记录开关状态并持久化。"""
        try:
            enabled = bool(sender.state())
        except Exception:
            enabled = bool(getattr(self, "_enabled", False))
        self._enabled = enabled
        try:
            Glyphs.defaults[PREF_ENABLED] = enabled
        except Exception:
            pass
        if enabled:
            print("自动保存间隔：已启用，下次启动 Glyphs 会自动套用保存的间隔。")
        else:
            print("自动保存间隔：已停用，启动时不自动套用（可手动输入秒数后按回车生效）。")

    def delayFieldChanged_(self, sender):
        """输入框回车：立即把输入框里的秒数写入系统。"""
        self._apply_from_field()

    # ==================================================== 内部实现
    @objc.python_method
    def _apply_from_field(self):
        raw = (self.tf_delay.stringValue() or "").strip()
        # 去掉用户可能顺手带的单位 / 空白（"秒"、"s"、全角空格等）
        for ch in (" ", "\u3000", "\u79d2", "s", "S"):
            raw = raw.replace(ch, "")
        try:
            value = float(raw)
        except Exception:
            self._set_input(self._delay)
            self._set_status_text(Glyphs.localize({
                'en': 'Invalid number; restored the last saved value.',
                'zh': '输入不是有效数字，已恢复上次保存的数值。'}))
            return

        if value < MIN_DELAY:
            value = MIN_DELAY
        if value > MAX_DELAY:
            value = MAX_DELAY

        self._delay = value
        try:
            Glyphs.defaults[PREF_DELAY] = value
        except Exception:
            pass
        self._set_input(value)

        if self._write_delay(value):
            self._last_applied = value
            print("自动保存间隔已设为 %s 秒。" % self._format_delay(value))
        else:
            self._set_status_text(Glyphs.localize({
                'en': 'Failed to apply.',
                'zh': '应用失败。'}))
        # 无论成败都刷新状态行，让「当前」反映系统里真正的值
        self._refresh_status()

    @objc.python_method
    def _write_delay(self, seconds):
        """把秒数写入 NSDocumentController；成功返回 True。"""
        if NSDocumentController is None:
            return False
        try:
            controller = NSDocumentController.sharedDocumentController()
        except Exception:
            controller = None
        if controller is None:
            return False
        try:
            controller.setAutosavingDelay_(float(seconds))
            return True
        except Exception as e:
            print("设置自动保存间隔失败: %s" % e)
            return False

    @objc.python_method
    def _read_delay(self):
        """读系统当前自动保存间隔（秒）；取不到返回 None。"""
        if NSDocumentController is None:
            return None
        try:
            controller = NSDocumentController.sharedDocumentController()
            return float(controller.autosavingDelay())
        except Exception:
            return None

    @objc.python_method
    def _refresh_status(self):
        """刷新状态行：优先读系统实际值，读不到才回落到本插件上次写入的值。"""
        current = self._read_delay()
        if current is None:
            current = getattr(self, "_last_applied", None)
        if current is None:
            self._set_status_text(Glyphs.localize({
                'en': 'Now: n/a',
                'zh': '当前：无法读取'}))
        else:
            self._set_status_text(
                Glyphs.localize({'en': 'Now: %s', 'zh': '当前：%s'})
                % self._format_current(current))

    @objc.python_method
    def _set_input(self, value):
        try:
            if getattr(self, "tf_delay", None) is not None:
                self.tf_delay.setStringValue_(self._format_delay(value))
        except Exception:
            pass

    @objc.python_method
    def _set_status_text(self, text):
        try:
            if getattr(self, "lbl_status", None) is not None:
                self.lbl_status.setStringValue_(text)
        except Exception:
            pass

    @objc.python_method
    def _format_delay(self, value):
        """把秒数格式化成不带多余小数的字符串（用于输入框与秒数显示）。"""
        try:
            v = float(value)
        except Exception:
            v = DEFAULT_DELAY
        if abs(v - round(v)) < 1e-6:
            return "%d" % int(round(v))
        return "%.2f" % v

    @objc.python_method
    def _format_current(self, seconds):
        """把「当前」间隔格式化：满 1 分钟按分钟显示，不足 1 分钟按秒显示。"""
        try:
            v = float(seconds)
        except Exception:
            v = DEFAULT_DELAY
        if v >= 60.0:
            minutes = v / 60.0
            if abs(minutes - round(minutes)) < 1e-6:
                txt = "%d" % int(round(minutes))
            else:
                txt = ("%.1f" % minutes)
            return Glyphs.localize({'en': '%s min', 'zh': '%s 分钟'}) % txt
        return Glyphs.localize({'en': '%s s', 'zh': '%s 秒'}) % self._format_delay(v)

    @objc.python_method
    def _read_pref_bool(self, key, default):
        try:
            return bool(Glyphs.defaults.get(key, default))
        except Exception:
            try:
                return bool(Glyphs.defaults[key])
            except Exception:
                return bool(default)

    @objc.python_method
    def _read_pref_float(self, key, default):
        try:
            return float(Glyphs.defaults.get(key, default))
        except Exception:
            try:
                return float(Glyphs.defaults[key])
            except Exception:
                return float(default)
