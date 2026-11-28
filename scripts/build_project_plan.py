"""Render the supplied project-plan section/table structure as a submission PDF."""
import argparse
from pathlib import Path
import json
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Flowable, PageBreak


class SystemDiagram(Flowable):
    def __init__(self, width):
        super().__init__()
        self.width, self.height = width, 91

    def draw(self):
        c = self.canv
        w, gap = (self.width - 36) / 4, 12
        xs = [i * (w + gap) for i in range(4)]
        def box(x, y, lines):
            c.setFillColor(colors.HexColor('#f3f5f7'))
            c.setStrokeColor(colors.HexColor('#4a525b'))
            c.rect(x, y, w, 29, fill=1, stroke=1)
            c.setFillColor(colors.black)
            c.setFont('Plan', 7.4)
            for i, line in enumerate(lines):
                c.drawCentredString(x+w/2, y+18-i*10, line)
        def arrow(x1,y1,x2,y2,label='',above=True):
            import math
            c.setStrokeColor(colors.HexColor('#4a525b'))
            c.setLineWidth(.6)
            c.line(x1,y1,x2,y2)
            theta=math.atan2(y2-y1,x2-x1)
            for turn in (-.5,.5):
                c.line(x2,y2,x2-4*math.cos(theta+turn),y2-4*math.sin(theta+turn))
            if label:
                c.setFont('Plan', 6.4)
                c.drawCentredString((x1+x2)/2, (y1+y2)/2+(4 if above else -9), label)
        box(xs[0],57,['USB 카메라','라즈베리파이 입력'])
        box(xs[1],57,['MediaPipe','Face / Hand / Pose'])
        box(xs[2],57,['Mobius · nCube AE','control / vision / feedback'])
        box(xs[3],57,['제어 PC 구독기','MQTT 수신 · 차량 판단'])
        arrow(xs[0]+w,71,xs[1],71)
        arrow(xs[1]+w,71,xs[2],71)
        arrow(xs[2]+w,75,xs[3],75)
        arrow(xs[3],65,xs[2]+w,65)
        box(xs[2],1,['Freeboard','핵심 값 · CSV'])
        box(xs[3],1,['Minecraft','가상 차량 · 채팅'])
        arrow(xs[2]+w/2,57,xs[2]+w/2,30)
        arrow(xs[3]+w/2+4,57,xs[3]+w/2+4,30)
        arrow(xs[3]+w/2-4,30,xs[3]+w/2-4,57)
        c.setFont('Plan',6.8)
        c.drawString(0,39,'영상 추론 → HTTP 저장 → MQTT 제어')
        c.drawString(0,26,'채팅 명령·제어 결과는 Mobius에 HTTP 저장')
        c.drawString(0,13,'Freeboard는 Mobius 최신값을 조회·시각화')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('content', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--font', default='C:/Windows/Fonts/malgun.ttf')
    parser.add_argument('--bold-font', default='C:/Windows/Fonts/malgunbd.ttf')
    args = parser.parse_args()
    data = json.loads(args.content.read_text(encoding='utf-8'))
    pdfmetrics.registerFont(TTFont('Plan', args.font))
    pdfmetrics.registerFont(TTFont('PlanBold', args.bold_font))
    body=ParagraphStyle('body',fontName='Plan',fontSize=10.1,leading=14.8,wordWrap='CJK',spaceAfter=0)
    bullet=ParagraphStyle('bullet',parent=body,leftIndent=9,firstLineIndent=0,bulletIndent=0,leading=14.3)
    title=ParagraphStyle('title',parent=body,fontName='PlanBold',fontSize=14,leading=20,alignment=TA_CENTER)
    identity=ParagraphStyle('identity',parent=body,fontName='PlanBold',fontSize=10,alignment=TA_RIGHT)
    heading=ParagraphStyle('heading',parent=body,fontName='PlanBold',fontSize=11.2,leading=17,spaceBefore=8,spaceAfter=5,keepWithNext=True)
    sub=ParagraphStyle('sub',parent=heading,fontSize=10.4,leading=15,spaceBefore=5,spaceAfter=4)
    refs=ParagraphStyle('refs',parent=body,fontSize=8.3,leading=12.5,spaceAfter=6,wordWrap='CJK')
    caption=ParagraphStyle('caption',parent=body,fontSize=8.2,alignment=TA_CENTER,spaceBefore=3,spaceAfter=3)
    width=A4[0]-170
    def p(text,style=body):
        if text.startswith('- ') and '\n' in text:
            return [Paragraph(escape(line[2:]),bullet,bulletText='-') for line in text.splitlines() if line.startswith('- ')]
        return Paragraph(escape(text).replace('\n','<br/>'),style)
    def table(rows,header=False):
        rows=[[p(cell) for cell in row] for row in rows]
        t=Table(rows,colWidths=[110,width-110],hAlign='LEFT')
        commands=[('GRID',(0,0),(-1,-1),.55,colors.black),('VALIGN',(0,0),(-1,-1),'MIDDLE'),
                  ('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),
                  ('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4)]
        if header:
            commands += [('BACKGROUND',(0,0),(-1,0),colors.HexColor('#dedede'))]
        t.setStyle(TableStyle(commands))
        return t
    story=[p(data['title'],title),Spacer(1,3),p(data['identity'],identity),Spacer(1,9),
           p(data['project']),p(data['recognition']),p('1. 문제점 또는 필요성',heading),p(data['need']),
           p('2. 제안 시스템',heading),p('2-1 전체 시스템',sub),SystemDiagram(width),
           p('시스템 구성 및 데이터 흐름',caption),p('2-2 구성',sub),
           table([['항목','내용'],['모델',data['model']],['Mobius 저장 데이터',data['data']],
                  ['판단 조건·자동 대응',data['rules']],['Minecraft 활용 방식',data['minecraft']]],True),
           PageBreak(),p('3. 구현 계획',heading),table([['재사용할 부분',data['reuse']],['수정·추가할 부분',data['new']]]),
           p('4. 기대 효과 및 한계',heading),table([['항목','내용'],['기대 효과',data['effect']],['한계',data['limits']]],True),
           p('5. 참고문헌',heading)]
    story += [p(ref,refs) for ref in data['references']]
    if data.get('reference_note'):
        story.append(p(data['reference_note'],refs))
    doc=SimpleDocTemplate(str(args.output),pagesize=A4,leftMargin=85,rightMargin=85,topMargin=48,bottomMargin=42,
                          title=data['title'],author='유승균',subject='MediaPipe 기반 마인크래프트 교통안전 디지털 트윈')
    story=[item for block in story for item in (block if isinstance(block,list) else [block])]
    doc.build(story)


if __name__=='__main__':
    main()
