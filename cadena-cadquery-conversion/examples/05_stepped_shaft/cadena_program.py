import cadquery as cq
from cadgen.selectors import PointOnEdgeSelector
from cadgen.extrude import extrude
from cadgen.shell import shell
from cadgen.hole import hole
from cadgen.revolve import revolve
from cadgen.orto_cut import orto_cut
from cadgen.sweep import sweep
from cadgen.gear import gear
from cadgen.spring import spring
from cadgen.sweep_adv import sweep_adv
from cadgen.loft import loft
r = None
r=revolve(r,(0,0,0),'YZ',"sketch().segment((0,-100),(0,100)).segment((13.5,100)).segment((13.5,50)).segment((25,50)).segment((25,-33.5)).segment((17,-33.5)).segment((16.5,-100)).close().assemble().finalize()",360,'Z')
