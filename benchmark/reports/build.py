from pathlib import Path
import json,io
from docx import Document
from docx.shared import Inches,Pt,RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT
from docx.opc.constants import RELATIONSHIP_TYPE as RT
root=Path('/workspace/scratch/bf91cb8f6aaf')
work=root/'contextmax-live'
out=root/'contextmax-report'
def read(p,default=None):
 try:return json.loads(p.read_text())
 except (OSError,ValueError):return default
runs=read(work/'sequential/requests.json',[]) or []
score=read(out/'adjudication.json',{}) or {}
revoked=bool(score.get('temporary_key_revoked'))
d=Document();sec=d.sections[0];sec.page_width=Inches(8.5);sec.page_height=Inches(11)
sec.top_margin=sec.bottom_margin=sec.left_margin=sec.right_margin=Inches(1)
for x in d.styles:
 if hasattr(x,'font'):
  x.font.name='Times New Roman';x.font.size=Pt(12);x.font.color.rgb=RGBColor.from_string('000000')
  rf=x.element.find('.//'+qn('w:rFonts'))
  if rf is not None:
   for a in ['asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme','csTheme']:rf.attrib.pop(qn('w:'+a),None)
   for a in ['ascii','hAnsi','eastAsia','cs']:rf.set(qn('w:'+a),'Times New Roman')
normal=d.styles['Normal'];normal.paragraph_format.line_spacing=1.1;normal.paragraph_format.space_after=Pt(6);normal.paragraph_format.space_before=Pt(0)
for nm,s in [('Title',19),('Heading 1',15),('Heading 2',13)]:
 x=d.styles[nm];x.font.size=Pt(s);x.font.bold=True;x.font.italic=False;x.paragraph_format.keep_with_next=True;x.paragraph_format.space_before=Pt(10 if nm!='Title' else 0);x.paragraph_format.space_after=Pt(6)
for x in d.styles['Title'].element.xpath('./w:pPr/w:pBdr/w:bottom'):x.set(qn('w:val'),'nil')
def p(s='',style=None):return d.add_paragraph(s,style=style)
def h(s):d.add_heading(s,1)
def link(para,label,url):
 el=OxmlElement('w:hyperlink');el.set(qn('r:id'),para.part.relate_to(url,RT.HYPERLINK,is_external=True))
 run=OxmlElement('w:r');rp=OxmlElement('w:rPr');st=OxmlElement('w:rStyle');st.set(qn('w:val'),'Hyperlink');rp.append(st);run.append(rp);tx=OxmlElement('w:t');tx.text=label;run.append(tx);el.append(run);para._p.append(el)
def tb(headers,rows,widths):
 t=d.add_table(rows=1,cols=len(headers));t.style='Table Grid';t.alignment=WD_TABLE_ALIGNMENT.CENTER;t.autofit=False
 for col,w in zip(t.columns,widths):col.width=Inches(w)
 for idx,row in enumerate([headers,*rows]):
  cells=t.rows[0].cells if idx==0 else t.add_row().cells
  tr=t.rows[idx]._tr.get_or_add_trPr(); nr=OxmlElement('w:cantSplit');tr.append(nr)
  if idx==0:tr.append(OxmlElement('w:tblHeader'))
  for c,w,val in zip(cells,widths,row):
   c.width=Inches(w);c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.TOP;c.text=str(val)
   pp=c.paragraphs[0];pp.paragraph_format.space_after=Pt(3);pp.paragraph_format.space_before=Pt(3);pp.paragraph_format.line_spacing=1.05
   for z in pp.runs:z.font.name='Times New Roman';z.font.size=Pt(11);z.bold=(idx==0)
   if idx==0:
    shade=OxmlElement('w:shd');shade.set(qn('w:fill'),'E7EDF4');c._tc.get_or_add_tcPr().append(shade)
 boundaries=OxmlElement('w:tblBorders')
 for nm in ('top','left','bottom','right','insideH','insideV'):
  tag=OxmlElement('w:'+nm);tag.set(qn('w:val'),'single');tag.set(qn('w:sz'),'4');tag.set(qn('w:color'),'D9D9D9');boundaries.append(tag)
 t._tbl.tblPr.append(boundaries)
 return t
def rerunrow(arm):
 j=read(work/f'sequential/{arm}.json'); e=read(work/f'sequential/{arm}.status.json'); req=[x for x in runs if x.get('arm')==arm]
 if j:
  u=[x.get('usage') or {} for x in j.get('samples',[])]; pp=sum(x.get('prompt_tokens') or 0 for x in u); cc=sum(x.get('completion_tokens') or 0 for x in u)
  evidence=score.get(arm,'No independent witness adjudication recorded.')
  return [arm.capitalize(),str(j.get('answer',{}).get('verdict','Unknown')),f"{pp:,} input; {cc:,} completion",evidence]
 if e:
  http=[x.get('http') for x in req if x.get('http')]
  return [arm.capitalize(),'Not scored',f'HTTP {http[-1]}' if http else (f"{req[-1]['elapsed_seconds']:.1f} s; no response" if req and req[-1].get('elapsed_seconds') else 'No complete response'),score.get(arm,e.get('message','No valid output.').replace('Savant ', '')[:160])]
 if req:
  return [arm.capitalize(),'Not scored','Attempt recorded','No final result was available.']
 return [arm.capitalize(),'Not run','No usage','No request was recorded for this arm.']
d.add_paragraph('Contextmaxxing Benchmark Report',style='Title')
p('11 December 2026. Savant 1.4 experiment.')
q=p();q.add_run('Recommendation: ').bold=True
q.add_run(score.get('recommendation','Do not claim a winner. Rollout Witness has the better executable offline demo, but a full-context advantage has not been established.'))
h('What the sequential rerun established')
p('One pinned public pgroll snapshot; same prompt, model, low reasoning effort and 17,000-token completion limit. Full context used the selected corpus directly. Retrieval used hybrid lexical and symbol lookup, with a bounded follow-up. The evaluator kept upstream test evidence and the fixing revision out of the prompt.')
tb(['Arm','Model verdict','Usage or status','Scoring evidence'],[rerunrow('full'),rerunrow('retrieval')],[.85,1.24,1.49,2.92])
p('The two retrieval requests reported 32,153 input and 22,084 completion tokens in total. The first response requested another lookup; it was not scored as the final verdict. Token totals include every completed call in an arm. The source ceilings were 524,288 UTF-8 bytes for full context and 65,536 bytes of retrieved evidence, not token equivalents. The earlier pilot and this sequential rerun use different output controls and should not be pooled.')
h('Offline ground truth')
q=p();q.add_run('Rollout Witness. ').bold=True;q.add_run('On local PostgreSQL 17.12, the same upstream test failed at pgroll c560500 and passed at 5572955. Only Docker startup was replaced with an isolated local database. A separate tutorial-derived schedule deliberately completed before the old client retired and produced SQLSTATE 42P01 on that client. ');link(q,'Upstream test and fix','https://github.com/xataio/pgroll/pull/831/files');q.add_run('.')
q=p();q.add_run('Context Merge Queue. ').bold=True;q.add_run('A plan-only check missed two seeded conflicts and one unknown, but an explicit deterministic policy adapter classified all six synthetic cases correctly. Reduced executable checks on pinned ANTLR and RestyGWT merges did not establish a harmful conflict in the examined cases. This does not reject the broader idea; it sets the bar for stronger data.');q.add_run(' ');link(q,'SAM benchmark and case data','https://spgroup.github.io/papers/sam-semantic-merge-tool.html');q.add_run('.')
d.add_page_break()
h('Earlier pilot: access worked, comparison did not')
tb(['Check','Observed result'],[['Official SubQ Savant smoke test','HTTP 200 and OK. The SubQ console showed $0.00 spend during the pilot.'],['Rollout full context, smaller arm','19,893 input tokens. Returned NO_EVIDENCE, without the source needed to establish the known failure.'],['Rollout full context, larger arm','The 6,000-token completion budget included reasoning and ended before a complete answer.'],['Rollout retrieval and both Merge Queue arms','No usable outputs. The initial runner did not retain enough error detail to distinguish transport, provider and response failures.']],[2.35,4.15])
h('What would justify committing to a build')
for x in [
 'Rollout Witness: find an unstated invariant across a genuinely mixed-release system and replay a witness against independent pre-fix and fixed controls. The pgroll result calibrates a real oracle; it is not proof of a repository-wide deployment advantage.',
 'Context Merge Queue: find an organic cross-artifact conflict that a healthy deterministic model and strong retrieval both miss. Existing semantic merge products are competition, not automatic disqualification. A rule that can already be expressed in the database should stay deterministic.',
 'Decision gate: require a complete matched comparison, cited evidence that supports the claim, independently executable witnesses and realistic passing or unknown controls. Failure to find a counterexample is not proof of safety. Do not generalize from a single fixture.'
]:p(x,'List Bullet')
q=p('The competition emphasizes what one Savant request can do that short-context retrieval cannot match; long context is its first tie-breaker. ');link(q,'Official rules','https://subq.ai/contextmax/rules');q.add_run('.')
if revoked:p('The temporary rerun key was revoked and the original keys were left untouched. SubQ’s console showed $0.00 total spend after the rerun.')
p('Next, test a smaller authentic tier with streamed responses, measure time to first token separately, and score each retrieval round before expansion. Keep the same decoding controls for both arms. The transport diagnostics are not evidence that the model found or missed the invariant.')
d.core_properties.title='Contextmaxxing Benchmark Report';d.core_properties.author='';d.core_properties.subject='Savant 1.4 paired falsification benchmark';d.save(out/'Contextmaxxing-Benchmark-Report.docx')
