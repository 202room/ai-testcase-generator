"""
修复 gen_four_modules.py 中的用例数据问题：
1. 去除步骤/预期中已有的序号前缀
2. 将预期结果中的操作动词（点击/进入/返回/滑动等）对应的动作补到操作步骤末尾
"""
import re

ACTION_VERBS = ['点击', '滑动', '长按', '拖拽', '输入', '选择', '查看', '等待',
                '勾选', '切换', '打开', '关闭', '跳转', '退出', '杀死', '杀掉',
                '开启', '上传', '下载', '保存', '删除', '添加', '安装', '卸载',
                '确认', '取消', '清除', '填写', '修改', '设置', '连接', '断开',
                '刷新', '加载', '返回', '进入', '到达']

EXPECTED_SIGNAL_WORDS = ['展示', '显示', '弹出', '提示', '跳转', '进入', '返回',
                         '不可', '无', '不', '隐藏', '置灰', '消失', 'Toast',
                         'toast', '弹窗', '半屏', '蒙版', '动画', '更新']

def is_action(text):
    """判断文本是否为操作描述"""
    for v in ACTION_VERBS:
        if text.startswith(v):
            return True
    return False

def find_action_in_expected(expected_item):
    """检查预期结果中是否包含操作动词"""
    for v in ACTION_VERBS:
        if v in expected_item:
            return True
    return False

# 这个脚本用于检测问题，手动修复后再运行 gen_four_modules.py
if __name__ == '__main__':
    # 读取生成脚本
    with open('scripts/gen_four_modules.py', 'r', encoding='utf-8') as f:
        content = f.read()

    # 查找所有 add_case 调用
    pattern = r"builder\.add_case\([^)]+\)"
    matches = re.findall(pattern, content, re.DOTALL)
    print(f"找到 {len(matches)} 个 add_case 调用")

    # 检查步骤/预期数量不匹配的
    issues = []
    for m in matches:
        # 提取 steps 和 expected 参数
        steps_match = re.search(r"steps=\[(.*?)\]", m, re.DOTALL)
        exp_match = re.search(r"expected=\[(.*?)\]", m, re.DOTALL)
        if steps_match and exp_match:
            steps_str = steps_match.group(1)
            exp_str = exp_match.group(1)
            # 粗略估算条目数
            step_items = [s.strip() for s in steps_str.split("',") if s.strip()]
            exp_items = [s.strip() for s in exp_str.split("',") if s.strip()]
            if len(step_items) != len(exp_items):
                # 提取 case name
                name_match = re.search(r"'([^']*-[^']*)'", m)
                case_name = name_match.group(1) if name_match else '?'
                issues.append(f"{case_name}: steps={len(step_items)}, expected={len(exp_items)}")

    if issues:
        print(f"\n步骤/预期数量不匹配 ({len(issues)} 处):")
        for i in issues:
            print(f"  {i}")
    else:
        print("\n所有步骤/预期数量匹配 ✅")
