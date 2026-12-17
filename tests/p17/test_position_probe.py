import unittest, tempfile,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools/p17'))
from preflight import inspect
import photoshopapi as api
import numpy as np
class Probe(unittest.TestCase):
 def test_positions(self):
  with tempfile.TemporaryDirectory() as d:
   for setter in [False,True]:
    doc=api.LayeredFile_8bit(api.enum.ColorMode.rgb,37,29)
    for x in [-7,-4,-2,-1,0,1,2,3,4,5]:
     for w in (2,3,5):
      l=api.ImageLayer_8bit(np.ones((4,2,w),dtype=np.uint8),str((x,w)),width=w,height=2,pos_x=x+w/2,pos_y=2)
      if setter:
       l.center_x=x+w/2
      doc.add_layer(l)
    path=Path(d)/(str(setter)+".psd")
    doc.write(path)
    print('POS17',setter,[(l['name'],l['left']) for l in inspect(path)['layers']])
