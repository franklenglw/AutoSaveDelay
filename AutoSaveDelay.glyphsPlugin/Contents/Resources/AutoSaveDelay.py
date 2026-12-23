# -*- coding: utf-8 -*-
from __future__ import annotations

"""
Auto Save Delay ・ Glyphs 3 调色板插件
------------------------------------------------------------------
用途：把 Glyphs 的「自动保存间隔」改成用户自定义的秒数（默认 300 秒 = 5 分钟）。

面板只有一行，从左到右依次是：
  [☑ 启用]  [ 300 ]  当前：5 分钟
    · 启用：勾选后每次启动 Glyphs 都会自动套用保存的间隔；不勾选则不动系统值。
    · 数值框：输入秒数（默认 300），按回车即刻生效（已去掉「应用」按钮）。
    · 当前：实时读取系统真正生效的间隔；满 1 分钟按分钟显示。

排版：
    · 「启用」、数值框、右侧「当前」三处文字统一对齐到同一条文字基线（底边齐平）。
    · 三处文字字号统一为 12pt，因此按基线对齐后底边天然一致。

实现接口：
  NSDocumentController.sharedDocumentController().autosavingDelay()        读当前值
  NSDocumentController.sharedDocumentController().setAutosavingDelay_(秒)  写新值

偏好持久化：Glyphs.defaults，键前缀 com.frankleng.AutoSaveDelay.*，独立保存。
"""

import objc
from AppKit import (
    NSView, NSMakeRect, NSViewWidthSizable,
    NSTextField, NSButton, NSControlSizeSmall,
    NSFont, NSColor, NSLayoutConstraint,
    NSLayoutAttributeFirstBaseline, NSLayoutRelationEqual,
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
TOP_PAD = 2.0        # 顶部留白：首行控件尽量贴近面板标题
BOTTOM_PAD = 6.0     # 底部留白
PANEL_W = 300.0
PANEL_H = TOP_PAD + ROW_H + BOTTOM_PAD    # 28

FIELD_W = 44.0     # 数值框：约 3 个数字宽
FIELD_H = 20.0     # 数值框高度：与参考插件数值框的行高（ROW_H = 20）一致
GAP = 6.0          # 复选框与数值框之间的小间距
STATUS_GAP = 14.0  # 数值框与右侧「当前」之间的固定间距，面板收窄也不被压缩
FONT_SIZE = 12.0   # 「启用」、数值框与「当前」文字统一用 12pt
# 复选框、数值框、状态文字不再各自按框高中线摆放；
# 三处文字通过 Auto Layout 对齐到同一条基线（第一基线），保证文字底边齐平。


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
        # 这一行的子控件改用 Auto Layout 布局（根面板视图仍由 Glyphs 用 frame 托管）：
        #   · 三个文字控件的「第一基线」锁在同一条线上，保证文字底边齐平；
        #   · 数值框与「当前」之间留出固定 STATUS_GAP，面板收窄时只从右侧截断，不重叠。
        pass

        # ---- 「启用」复选框（基线对齐基准）----
        self.cb_enabled = NSButton.alloc().initWithFrame_(NSMakeRect(0, 0, 120.0, ROW_H))
        try:
            self.cb_enabled.setButtonType_(_NSButtonTypeSwitch)
        except Exception:
            try:
                self.cb_enabled.setButtonType_(3)
            except Exception:
                pass
        self.cb_enabled.setTitle_(Glyphs.localize({'en': 'Enable', 'zh': '启用'}))
        self.cb_enabled.setControlSize_(NSControlSizeSmall)
        # 显式把复选框文字也设为 12pt，与数值框、「当前」同号，基线才会真正齐平
        self.cb_enabled.setFont_(NSFont.systemFontOfSize_(FONT_SIZE))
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

        # ---- 只读状态：当前实际生效的间隔（与「启用」同一基线）----
        self.lbl_status = NSTextField.alloc().initWithFrame_(
            NSMakeRect(0, 0, 120.0, ROW_H))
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

        # 三个控件都交给 Auto Layout，并加入面板
        for ctrl in (self.cb_enabled, self.tf_delay, self.lbl_status):
            ctrl.setTranslatesAutoresizingMaskIntoConstraints_(False)
            self._view.addSubview_(ctrl)

        # 水平排列：左边距 → 启用 → 小间距 → 数值框(固定宽) → 固定间距 → 当前(占满剩余) → 右边距
        # 复选框锁成文字实际宽度，避免面板有富余空间时它被横向拉长、把数值框顶到右边
        try:
            cb_width = float(self.cb_enabled.fittingSize().width)
        except Exception:
            cb_width = 64.0
        if cb_width <= 0:
            cb_width = 64.0
        metrics = {
            "PADX": PAD_X,
            "GAP": GAP,
            "SGAP": STATUS_GAP,
            "FIELDW": FIELD_W,
            "FIELDH": FIELD_H,
            "TOPPAD": TOP_PAD,
            "CBW": cb_width,
        }
        views = {
            "cb": self.cb_enabled,
            "tf": self.tf_delay,
            "lb": self.lbl_status,
        }
        h_formats = [
            "H:|-(PADX)-[cb(==CBW)]-(GAP)-[tf(==FIELDW)]-(SGAP)-[lb]-(PADX)-|",
        ]
        for fmt in h_formats:
            self._view.addConstraints_(NSLayoutConstraint.constraintsWithVisualFormat_options_metrics_views_(
                fmt, 0, metrics, views))

        # 垂直方向：数值框顶边距面板标题 TOP_PAD，高度锁定为 FIELD_H（与参考插件一致）；
        # 复选框与状态文字用基线跟它锁齐。
        self._view.addConstraints_(NSLayoutConstraint.constraintsWithVisualFormat_options_metrics_views_(
            "V:|-(TOPPAD)-[tf(==FIELDH)]", 0, metrics, views))
        for other in (self.cb_enabled, self.lbl_status):
            self._view.addConstraint_(NSLayoutConstraint.constraintWithItem_attribute_relatedBy_toItem_attribute_multiplier_constant_(
                other, NSLayoutAttributeFirstBaseline,
                NSLayoutRelationEqual,
                self.tf_delay, NSLayoutAttributeFirstBaseline,
                1.0, 0.0))

        # 内容压缩优先级：状态文字可以被压缩（尾部截断），复选框与数值框保持固有宽度
        try:
            self.lbl_status.setContentCompressionResistancePriority_forOrientation_(
                490.0, 1)    # NSLayoutConstraintOrientationHorizontal = 1
        except Exception:
            pass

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
        """把「当前」间隔格式化：0 或更小表示禁止自动保存，满 1 分钟按分钟显示，不足 1 分钟按秒显示。"""
        try:
            v = float(seconds)
        except Exception:
            v = DEFAULT_DELAY
        # Cocoa 语义：autosavingDelay = 0 即关闭周期自动保存，此处直接显示为「禁止自动保存」
        if v <= 0.0:
            return Glyphs.localize({
                'en': 'Autosave disabled',
                'zh': '禁止自动保存'})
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
