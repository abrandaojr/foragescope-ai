"""Draw a scientific workflow with original grayscale explanatory illustrations."""
import json,sys,subprocess
from pathlib import Path
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle,Ellipse,Polygon,PathPatch,FancyArrowPatch,Arc
from matplotlib.path import Path as MPath
from matplotlib.transforms import Affine2D
ROOT=Path(__file__).resolve().parents[1];WS=ROOT/'vendor' if (ROOT/'vendor').is_dir() else ROOT.parents[2]
sys.path.insert(0,str(WS/'shared/tools'))
from science_figures import figure,save,use_science_style,panel_label
from spatial import countries
from brand import PALETTE
INK='#343B3D';MID='#747C7D';LIGHT='#D7DCDD';PALE='#F0F2F2';WHITE='#FFFFFF'
METHOD=json.loads((ROOT/'config/method.json').read_text())

class Pen:
    def __init__(self,ax,x,y,scale):self.ax=ax;self.t=Affine2D().scale(scale).translate(x,y)+ax.transData
    def patch(self,p):p.set_transform(self.t);self.ax.add_patch(p)
    def line(self,xy,color=INK,lw=.8,ls='-'):self.ax.plot(*zip(*xy),transform=self.t,color=color,lw=lw,ls=ls,solid_capstyle='round')
    def rect(self,x,y,w,h,fill=WHITE,lw=.8):self.patch(Rectangle((x,y),w,h,facecolor=fill,edgecolor=INK,lw=lw))
    def ellipse(self,x,y,w,h,fill=WHITE,lw=.8,angle=0):self.patch(Ellipse((x,y),w,h,angle=angle,facecolor=fill,edgecolor=INK,lw=lw))
    def poly(self,xy,fill=WHITE,lw=.8):self.patch(Polygon(xy,closed=True,facecolor=fill,edgecolor=INK,lw=lw))
    def curve(self,vertices,codes,fill='none',lw=.8):self.patch(PathPatch(MPath(vertices,codes),facecolor=fill,edgecolor=INK,lw=lw))

def world(p):
    p.rect(0,.13,1,.68,PALE)
    for row in countries().values():
        if row['code']=='ATA':continue
        g=row['geometry']
        for poly in [g]if g.geom_type=='Polygon'else g.geoms:
            p.poly([((x+180)/360,.15+(y+60)/150*.64)for x,y in poly.exterior.coords],fill=LIGHT,lw=.18)
    for x in [.25,.5,.75]:p.line([(x,.14),(x,.8)],color=MID,lw=.3)
    for y in [.36,.58]:p.line([(0,y),(1,y)],color=MID,lw=.3)
    p.ellipse(.61,.41,.12,.12,WHITE,.7);p.line([(.66,.37),(.77,.22)],lw=.7)

def region(p):
    g=countries()['KEN']['geometry'];x0,y0,x1,y1=g.bounds
    for poly in [g]if g.geom_type=='Polygon'else g.geoms:
        p.poly([(.14+(x-x0)/(x1-x0)*.67,.04+(y-y0)/(y1-y0)*.9)for x,y in poly.exterior.coords],PALE)
    p.line([(.32,.22),(.5,.43),(.61,.59),(.7,.74)],MID,.5)
    p.line([(.24,.55),(.5,.43),(.75,.37)],MID,.5)

def grid(p):
    for r in range(3):
        for c in range(3):p.rect(.05+c*.3,.05+r*.3,.3,.3,fill=LIGHT if(r,c)==(1,1)else WHITE,lw=.45)
    p.rect(.35,.35,.3,.3,fill='none',lw=1.2)

def rain(p):
    p.curve([(.08,.46),(-.02,.7),(.25,.76),(.25,.94),(.59,.95),(.65,.73),(.96,.75),(1,.44),(.08,.46)],
            [MPath.MOVETO]+[MPath.CURVE3]*8,fill=PALE)
    for x in [.22,.48,.74]:p.line([(x,.31),(x-.1,.08)],MID,1)

def soil(p):
    p.rect(.08,.05,.84,.65,PALE)
    for y,fill in [(.05,LIGHT),(.28,WHITE),(.49,PALE)]:p.rect(.08,y,.84,.21,fill,lw=.4)
    p.line([(.5,.72),(.5,.98)],lw=.7)
    p.poly([(.5,.83),(.22,.98),(.29,.76)],LIGHT,.5);p.poly([(.5,.82),(.76,.96),(.7,.74)],LIGHT,.5)
    p.line([(.5,.7),(.49,.49),(.34,.28),(.4,.14)],MID,.5);p.line([(.49,.49),(.68,.34),(.73,.18)],MID,.5)

def tube(p):
    p.line([(.28,.94),(.72,.94)],lw=.9)
    p.curve([(.33,.94),(.33,.2),(.33,-.01),(.5,-.01),(.67,-.01),(.67,.2),(.67,.94)],
            [MPath.MOVETO,MPath.LINETO,MPath.CURVE3,MPath.CURVE3,MPath.CURVE3,MPath.CURVE3,MPath.LINETO],fill=PALE)
    p.line([(.34,.48),(.66,.48)],MID,.7)
    for y in [.6,.72,.84]:p.line([(.57,y),(.66,y)],MID,.5)

def sliders(p):
    for y,x in [(.2,.72),(.5,.32),(.8,.56)]:p.line([(.05,y),(.95,y)],MID,.8);p.ellipse(x,y,.12,.17,WHITE,.8)

def paper(p):
    p.rect(.16,.12,.72,.8,PALE,.6);p.rect(.07,.03,.72,.8,WHITE,.8)
    p.rect(.16,.53,.21,.19,LIGHT,.4)
    for x,y,w in [(.45,.7,.24),(.45,.59,.24),(.16,.4,.52),(.16,.29,.52),(.16,.18,.37)]:p.line([(x,y),(x+w,y)],MID,.5)

def grass(p):
    for a,b in [((.48,.18),(.1,.94)),((.5,.18),(.58,1)),((.52,.18),(.94,.8))]:
        x,y=a;xx,yy=b;p.curve([(x,y),(x-.1,(y+yy)/2),(xx,yy),(xx+.07,(y+yy)/2),(x,y)], [MPath.MOVETO]+[MPath.CURVE3]*4,fill=LIGHT,lw=.6)
    for x in [.35,.5,.65]:p.line([(.5,.2),(x,.02)],MID,.5)

def funnel(p):
    p.poly([(.02,.91),(.98,.91),(.62,.43),(.62,.08),(.38,.02),(.38,.43)],PALE,.8)
    for x in [.22,.5,.78]:p.line([(x,.98),(x,.92)],MID,.6)

def compare(p):
    # Neutral cartographic symbols explain the operation; no synthetic suitability values.
    for dx in [0,.53]:
        p.rect(dx,.18,.45,.64,WHITE,.7)
        g=countries()['KEN']['geometry'];x0,y0,x1,y1=g.bounds
        for poly in [g]if g.geom_type=='Polygon'else g.geoms:
            p.poly([(dx+.07+(x-x0)/(x1-x0)*.31,.25+(y-y0)/(y1-y0)*.5)for x,y in poly.exterior.coords],PALE,.4)
    p.line([(.5,.05),(.5,.94)],INK,.8);p.ellipse(.5,.48,.12,.12,WHITE,.8)
    p.line([(.26,.07),(.72,.07)],MID,.6);p.line([(.26,.07),(.33,.12)],MID,.6);p.line([(.26,.07),(.33,.02)],MID,.6);p.line([(.72,.07),(.65,.12)],MID,.6);p.line([(.72,.07),(.65,.02)],MID,.6)

def magnifier(p):
    p.rect(.05,.21,.64,.7,PALE,.6)
    for y in [.75,.62,.49]:p.line([(.14,y),(.58,y)],MID,.5)
    p.ellipse(.62,.47,.48,.48,WHITE,1);p.line([(.79,.29),(.99,.04)],INK,1.6)
    p.line([(.49,.48),(.59,.39),(.76,.57)],MID,.8)

def gap(p):
    p.poly([(.5,.94),(.98,.08),(.02,.08)],WHITE,.8)
    p.line([(.5,.64),(.5,.36)],MID,1.4);p.ellipse(.5,.22,.045,.045,MID,.5)

def folder(p):
    p.poly([(.03,.08),(.03,.84),(.38,.84),(.48,.69),(.97,.69),(.97,.08)],PALE,.7)
    p.rect(.17,.2,.64,.59,WHITE,.5)
    for y in [.63,.49,.35]:p.line([(.27,y),(.71,y)],MID,.5)

def download(p):
    p.rect(.08,.08,.84,.2,PALE,.6);p.line([(.5,.95),(.5,.39)],INK,1.1);p.line([(.28,.6),(.5,.38),(.72,.6)],INK,1.1)

def report(p):
    p.rect(.09,.03,.76,.92,WHITE,.8)
    p.rect(.18,.43,.58,.4,PALE,.5)
    p.line([(.23,.65),(.4,.73),(.61,.53),(.72,.65)],MID,.5)
    for y in [.32,.22,.12]:p.line([(.18,y),(.73,y)],MID,.5)

ICONS={'a':[world,region,grid],'b':[rain,soil,tube,sliders],'c':[paper,grass,funnel],'d':[compare,sliders],'e':[paper,magnifier,gap],'f':[report,folder,download]}

def draw_stage(ax,ident,with_text=True):
    ax.set_xlim(0,1);ax.set_ylim(0,1);ax.axis('off')
    icons=ICONS[ident];n=len(icons)
    size=.25 if n<=3 else .2
    if not with_text:size=.55 if n<=3 else .43
    for i,icon in enumerate(icons):
        if with_text:x=.04+i*(.93/max(n,1));y=.36
        else:x=.1+i*(1.8/max(n,1));y=.2
        icon(Pen(ax,x,y,size))
    if with_text:
        stage=next(s for s in METHOD['stages']if s['id']==ident)
        panel_label(ax,ident.upper(),x=.01,y=.99,size=11)
        ax.text(.01,.89,stage['figure_label'],va='top',fontsize=11,fontweight='bold',color=PALETTE['primary'])
        # Figure labels are procedural descriptions, not an internal figure title.
        note=stage['figure_note'].replace(' · ','\n',1) if ident in ['a','b','c','e','f']else stage['figure_note']
        ax.text(.01,.25,note,va='top',fontsize=11,linespacing=1.3,color=INK)
        if stage['references']:ax.text(.97,.02,stage['references'],ha='right',fontsize=11,color=MID)
    else:ax.set_xlim(0,2);ax.set_ylim(0,1.05)

def build_method():
    use_science_style(font_pt=11)
    fig,axes=figure('3col',height_cm=10.35,nrows=2,ncols=3)
    fig.set_layout_engine(None);fig.subplots_adjust(left=.035,right=.97,top=.94,bottom=.06,wspace=.16,hspace=.38)
    order=['a','b','c','f','e','d']
    for ax,ident in zip(axes.flat,order):draw_stage(ax,ident)
    for ax0,ax1 in [(axes[0,0],axes[0,1]),(axes[0,1],axes[0,2]),(axes[1,2],axes[1,1]),(axes[1,1],axes[1,0])]:
        b0=ax0.get_position();b1=ax1.get_position();right=b1.x0>b0.x0
        p0=(b0.x1+.004,b0.y0+b0.height*.52)if right else(b0.x0-.004,b0.y0+b0.height*.52)
        p1=(b1.x0-.006,b1.y0+b1.height*.52)if right else(b1.x1+.006,b1.y0+b1.height*.52)
        fig.add_artist(FancyArrowPatch(p0,p1,transform=fig.transFigure,arrowstyle='-|>',mutation_scale=7,lw=.7,color=MID))
    b0=axes[0,2].get_position();b1=axes[1,2].get_position()
    fig.add_artist(FancyArrowPatch((b0.x0+b0.width*.53,b0.y0-.015),(b1.x0+b1.width*.53,b1.y1+.015),transform=fig.transFigure,arrowstyle='-|>',mutation_scale=7,lw=.7,color=MID))
    # A dashed return path makes scenario exploration an explicit iteration.
    from matplotlib.path import Path as DrawPath
    start=axes[1,2].get_position();end=axes[0,1].get_position()
    verts=[(start.x0-.016,start.y1+.025),(start.x0-.025,.5),(end.x0+end.width*.55,.5),(end.x0+end.width*.55,end.y0-.012)]
    fig.add_artist(FancyArrowPatch(path=DrawPath(verts,[DrawPath.MOVETO,DrawPath.LINETO,DrawPath.LINETO,DrawPath.LINETO]),transform=fig.transFigure,arrowstyle='-|>',mutation_scale=7,lw=.7,linestyle='--',color=PALETTE['primary']))
    fig.text(end.x0+end.width*.55+.012,.512,'Adjust again',fontsize=11,color=PALETTE['primary'],ha='left',va='bottom')
    save(fig,ROOT/'outputs/foragescope_method')
    dest=ROOT/'outputs/method_panels';dest.mkdir(exist_ok=True)
    for stage in METHOD['stages']:
        fig,ax=figure('3col',height_cm=10.35);fig.set_layout_engine(None);fig.subplots_adjust(left=.03,right=.97,top=.97,bottom=.03);draw_stage(ax,stage['id'],False);save(fig,dest/stage['id'])
    guard=WS/'shared/tools/ai_trace_guard.py'
    if guard.exists():subprocess.run([sys.executable,str(guard),'clean',str(ROOT/'outputs/foragescope_method.png'),str(dest),'--apply'],check=True)
if __name__=='__main__':build_method()
