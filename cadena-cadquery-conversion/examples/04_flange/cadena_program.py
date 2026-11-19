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
r=revolve(r,(0,0,0),'YZ',"sketch().segment((20,-30),(20,30)).segment((44,30)).segment((44,-14)).segment((100,-14)).segment((100,-30)).close().assemble().finalize()",360,'Z')
r=hole(r,(-76,0,-30),'XY',"sketch().push([(-76,0)]).circle(7).finalize()",16)
r=hole(r,(-38,-66,-30),'XY',"sketch().push([(-38,-66)]).circle(7).finalize()",16.5)
r=hole(r,(76,0,-30),'XY',"sketch().push([(76,0)]).circle(7).finalize()",16.5)
r=hole(r,(38,-66,-30),'XY',"sketch().push([(38,-66)]).circle(7).finalize()",16.5)
