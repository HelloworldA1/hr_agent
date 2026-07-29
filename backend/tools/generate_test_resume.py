"""生成一份高匹配度测试简历 PDF（数据标注岗位，目标评级 A/B）"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fpdf import FPDF


class ChinesePDF(FPDF):
    def __init__(self):
        super().__init__()
        if sys.platform == "win32":
            font_path = "C:\\Windows\\Fonts\\msyh.ttc"
            if not os.path.exists(font_path):
                font_path = "C:\\Windows\\Fonts\\simsun.ttc"
        else:
            font_path = "/System/Library/Fonts/PingFang.ttc"
            if not os.path.exists(font_path):
                font_path = "/System/Library/Fonts/STHeiti Light.ttc"
        self.add_font("chinese", "", font_path)

    def section_title(self, title):
        self.set_font("chinese", size=14)
        self.set_text_color(30, 80, 160)
        self.cell(0, 10, title, ln=True)
        self.set_draw_color(30, 80, 160)
        self.line(self.get_x(), self.get_y(), self.get_x() + 190, self.get_y())
        self.ln(3)
        self.set_text_color(0, 0, 0)

    def body_text(self, text):
        self.set_font("chinese", size=11)
        self.multi_cell(0, 6, text)
        self.ln(2)


def generate():
    pdf = ChinesePDF()
    pdf.add_page()

    # 姓名和联系方式
    pdf.set_font("chinese", size=20)
    pdf.cell(0, 12, "郑逸凡", ln=True, align="C")
    pdf.set_font("chinese", size=10)
    pdf.set_text_color(100, 100, 100)
    pdf.cell(0, 7, "电话：12345678901 | 邮箱：yifanzheng@example.com | 上海", ln=True, align="C")
    pdf.set_text_color(0, 0, 0)
    pdf.ln(8)

    # 教育背景
    pdf.section_title("教育背景")
    pdf.body_text(
        "上海大学  |  中国语言文学（方言方向）  |  本科  |  2018.09 - 2022.06\n"
        "- 主修课程：现代汉语、方言学、语音学、语料库语言学、社会语言学\n"
        "- 毕业论文：《上海方言词汇在青年群体中的使用现状调查》\n"
        "- GPA：3.7/4.0，获校级二等奖学金 2 次"
    )

    # 工作经历
    pdf.section_title("工作经历")
    pdf.body_text(
        "上海言知科技有限公司  |  方言数据标注质检员  |  2022.07 - 2025.05\n"
        "- 负责上海方言音频数据的质检工作，日均处理 300+ 条音频，准确率保持在 99.2% 以上\n"
        "- 逐字核对标注员撰写的文本与原始音频，修正错别字、漏字、多字等问题\n"
        "- 维护并扩展公司内部上海方言词库，累计新增收录方言词条 1200+\n"
        "- 对音频有效性进行综合评估，制定清晰度与完整性判定标准\n"
        "- 定期汇总典型错误案例并向标注团队反馈，推动标注准确率从 94% 提升至 97%\n"
        "- 参与标注规范文档的编写与修订，涵盖标点符号、专有名词、语气词等处理细则"
    )

    pdf.body_text(
        "上海市语言文字工作委员会（实习）  |  方言调查助理  |  2021.09 - 2022.03\n"
        "- 参与上海地区方言语音采集项目，完成 50+ 位发音人的访谈录音\n"
        "- 协助整理方言语料并进行初步标注，熟练使用 Praat 语音分析软件\n"
        "- 查阅方言词典对特殊词汇进行校对与归档"
    )

    # 专业技能
    pdf.section_title("专业技能")
    pdf.body_text(
        "- 方言能力：精通上海方言（母语水平），能准确理解口语表达、俚语及文化背景\n"
        "- 文字功底：文字敏感度高，细心耐心，能敏锐发现文本中的各类错误\n"
        "- 工具使用：熟练使用 Office 全套、WPS、石墨文档；熟练掌握 Praat、ELAN 等标注工具\n"
        "- 学习能力：善于查阅资料和主动学习，能快速掌握新工具和新规范\n"
        "- 方言研究：热衷于方言文化保护，有方言词库建设实践经验"
    )

    # 证书
    pdf.section_title("证书与荣誉")
    pdf.body_text(
        "- 普通话水平测试一级甲等\n"
        "- 全国大学生语言文字能力竞赛一等奖\n"
        "- CET-6 580 分"
    )

    # 自我评价
    pdf.section_title("自我评价")
    pdf.body_text(
        "具有多年方言数据标注与质检经验，精通上海方言，对方言词汇和文化有深入了解。"
        "工作细致耐心，文字敏感度高，擅长发现并纠正文本中的细微错误。"
        "具备方言词库建设经验，能够独立完成新词整理和词典校对工作。"
        "热爱语言文字事业，愿意长期从事方言保护与数据质量相关工作。"
    )

    # 输出
    output_dir = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "data", "test_resumes"
    )
    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, "郑逸凡_数据标注_测试简历.pdf")
    pdf.output(output_path)
    print(f"简历已生成: {output_path}")
    return output_path


if __name__ == "__main__":
    generate()
