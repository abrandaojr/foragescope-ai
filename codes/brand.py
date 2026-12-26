"""Project identity shared by the map interface and delivery documents."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
DESIGN=json.loads((ROOT/'config/design.json').read_text())
NAME=DESIGN['platform']['name']
PALETTE=DESIGN['palette']

def mark(c,x,y,size=20):
    """A map grid crossed by an adjustable-condition slider."""
    c.saveState()
    c.setStrokeColor(PALETTE['primary']);c.setLineWidth(.7)
    step=size/3
    for row,col in [(0,0),(0,1),(0,2),(1,0),(1,2),(2,0),(2,1),(2,2)]:
        c.setFillColor(PALETTE['primary'] if (row,col) in [(0,0),(2,2)] else PALETTE['surface'])
        c.rect(x+col*step,y+row*step,step-1,step-1,fill=1,stroke=1)
    c.setLineWidth(1.2);c.line(x-2,y+size/2,x+size+2,y+size/2)
    c.setFillColor(PALETTE['primary']);c.circle(x+size*.6,y+size/2,size*.11,fill=1,stroke=0)
    c.restoreState()
