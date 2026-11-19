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
r=extrude(r,(0,0,7.5),'XY',"sketch().push([(0,0)]).rect(200,125).push([(-80,-42.5)]).circle(7,mode='s').push([(-80,42.5)]).circle(7.5,mode='s').push([(80,42.5)]).circle(7.5,mode='s').push([(80,-42.5)]).circle(7,mode='s').finalize()",-15)
