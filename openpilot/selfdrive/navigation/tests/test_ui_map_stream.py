"""Exercise the production mapsd loop with isolated IPC and deterministic tiles."""
import sys
from types import SimpleNamespace as NS

import numpy as np
import pytest

from openpilot.selfdrive.navigation import mapsd


@pytest.mark.parametrize('model,ui,phone', [
  (False, True, False), (True, True, False), (True, False, False),
  (False, True, True), (True, True, True), (False, False, False),
])
def test_ui_demand_and_phone_activity_do_not_enable_model_map(monkeypatch, model, ui, phone):
  from openpilot.cereal import messaging
  from openpilot.common import params, realtime, runtime_diagnostics
  from openpilot.selfdrive.navigation import tiles

  sent, renders, calls, preview, diagnostics = {}, [], [], {}, {}
  values = {'UsbGpuActive': model, 'CarrotNaviOnroad': ui, 'CarrotNaviPhoneMapActive': phone}
  monkeypatch.setattr(params, 'Params', lambda: NS(get_bool=lambda k: values.get(k, False),
                                                 get_int=lambda k: 0, get=lambda k: ''))
  sm = {'navRoute': NS(carrotRouteId=1)}

  class SM(dict):
    updated = {'navRoute': True}
    valid = {'navRoute': True, 'navInstructionCarrot': True}
    recv_time = {'navInstructionCarrot': 100.}

    def update(self, _):
      pass

  monkeypatch.setattr(messaging, 'SubMaster', lambda _: SM(sm))
  monkeypatch.setattr(mapsd, 'time', NS(monotonic=lambda: 100., process_time=lambda: 0.))
  monkeypatch.setattr(mapsd, 'jetlink_map_demand', lambda **kw: False)
  monkeypatch.setattr(mapsd, 'preview_fresh', lambda _: False)
  monkeypatch.setattr(mapsd, 'write_preview', lambda image, reason: preview.update(image=image.copy(), reason=reason))
  monkeypatch.setattr(mapsd, 'route_coordinates', lambda _: np.array([[0., 0.], [0., 0.01]]))
  monkeypatch.setattr(mapsd, 'RouteTracker', lambda _: NS(update_pose=lambda *args: (0., 0., 0.)))
  monkeypatch.setattr(mapsd, 'ParkedPosition', lambda: NS(held=False, update=lambda _: NS(longitude=0., latitude=0., speed=0., time=100.)))
  monkeypatch.setattr(mapsd, 'PMTiles', lambda _: NS(close=lambda: None))
  monkeypatch.setattr(tiles, 'RemoteTiles', lambda: object())
  monkeypatch.delenv('MAPBOX_TOKEN', raising=False)

  class Renderer:
    def __init__(self, archive, **kw):
      self.ui = bool(kw)
      self.roads = object()
      renders.append(self)

    def render(self, *args):
      calls.append('ui' if self.ui else 'model')
      return NS(valid=True, image=np.full((256, 256), 225 if self.ui else 115, dtype=np.uint8))

  monkeypatch.setattr(mapsd, 'MapRenderer', Renderer)

  class Server:
    def __init__(self, name):
      self.name = name

    def create_buffers_with_sizes(self, *args):
      pass

    def start_listener(self):
      pass

    def send(self, stream, data, *args):
      sent[self.name] = data

  monkeypatch.setitem(sys.modules, 'msgq.visionipc', NS(VisionIpcServer=Server,
                                                     VisionStreamType=NS(VISION_STREAM_MAP=1)))
  monkeypatch.setattr(runtime_diagnostics, 'RuntimeDiagnostics', lambda *args, **kw: NS(record=diagnostics.update))

  class StopLoop(Exception):
    pass

  def stop():
    raise StopLoop

  monkeypatch.setattr(realtime, 'Ratekeeper', lambda *args, **kw: NS(frame=1, keep_time=stop))
  monkeypatch.setattr(mapsd, 'os', NS(environ={}))  # no affinity/scheduler/nice changes
  with pytest.raises(StopLoop):
    mapsd.main()
  assert set(sent['mapsd']) == {115 if model else 0}
  assert set(sent['mapsd_ui']) == {225 if ui and not phone else 0}
  assert sum(renderer.ui for renderer in renders) == int(ui and not phone)
  assert calls.count('model') == int(model)
  assert calls.count('ui') == int(ui and not phone)
  if ui and not phone:
    assert renders[1].roads is renders[0].roads
  assert diagnostics['context']['map_valid'] is model
  assert diagnostics['context']['ui_map_valid'] is (ui and not phone)
  assert preview['reason'] == ('ready' if model else 'idle')
  assert preview['image'].tobytes() == sent['mapsd']
