import os, re, unittest
from pathlib import Path
from app.constants import FLOW_NODES, FLOW_IDS, RULES, RULE_TO_NODES, MODULE_NODE
from app.baseline import Baseline
from app.sandbox import SandboxBackend
from app.engine import AutomationEngine
from app.ledger import Ledger
from app.models import PlayerRequests
import tempfile

ROOT = Path(__file__).resolve().parent.parent


class TestFlowCoverage(unittest.TestCase):
    def test_docs_contain_every_node_and_rule(self):
        md = (ROOT / 'docs' / 'flowchart.md').read_text(encoding='utf-8')
        html = (ROOT / 'docs' / 'flowchart.html').read_text(encoding='utf-8')
        for nid in FLOW_IDS:
            self.assertIn(nid, md)
            self.assertIn(nid, html)
        for rid in RULES:
            self.assertIn(rid, md)
            self.assertIn(rid, html)

    def test_rule_nodes_mapping_valid(self):
        self.assertEqual(set(RULES.keys()), {f'R{i}' for i in range(1, 9)})
        for rid, nodes in RULE_TO_NODES.items():
            self.assertTrue(nodes)
            for n in nodes:
                self.assertIn(n, FLOW_IDS)
        for mod, nid in MODULE_NODE.items():
            self.assertIn(nid, FLOW_IDS)

    def test_rule_functions_present(self):
        import app.rules as r
        for fn in ['plan_hatch', 'plan_seed_purchase', 'plan_paipai', 'choose_table_food', 'plan_table_add', 'farmland_gate', 'totem_gate', 'pet_duty_plan', 'plan_sales', 'is_decoration']:
            self.assertTrue(callable(getattr(r, fn, None)), fn)

    def test_no_recording_apis_in_app(self):
        bad = ['MediaProjection', 'MediaRecorder', 'screenrecord', 'ScreenRecord', 'VideoCapture', 'FFmpeg', '录屏文件']
        for p in (ROOT / 'app').glob('*.py'):
            txt = p.read_text(encoding='utf-8')
            for b in bad:
                self.assertNotIn(b, txt, f'{b} in {p.name}')

    def test_feature_scan_only_still_frame_and_delete(self):
        v = (ROOT / 'app' / 'vision.py').read_text(encoding='utf-8')
        self.assertIn('screencap', v)
        self.assertIn('unlink', v)
        self.assertNotIn('addFrame', v)

    def test_no_manual_realtime_state_entry(self):
        ui = (ROOT / 'app' / 'ui.py').read_text(encoding='utf-8')
        self.assertNotIn('homestead_state.json', ui)
        self.assertNotIn('粘贴状态', ui)
        engine = (ROOT / 'app' / 'engine.py').read_text(encoding='utf-8')
        self.assertIn('N02', engine)

    def test_sandbox_cycle_hits_flow_nodes(self):
        base = Baseline(str(ROOT))
        sb = SandboxBackend(base)
        tmp = tempfile.mkdtemp()
        evs = []
        eng = AutomationEngine(sb, base, Ledger(os.path.join(tmp, 'l.json')), PlayerRequests(sell_extra=['面包*1']), os.path.join(tmp, 's.json'), on_event=evs.append)
        res = eng.run_cycle()
        self.assertTrue(res['ok'])
        nodes = {e.node for e in evs}
        for nid in ['N00', 'N01', 'N02', 'N03', 'N04', 'G6', 'N05', 'N06', 'N07', 'N08', 'N09', 'N10', 'N11', 'N12', 'N13']:
            self.assertIn(nid, nodes, nid)
        verbs = {x['verb'] for x in res['results']}
        for v in ['buy_seed', 'harvest', 'water', 'plant', 'grind', 'cook_gold', 'table_add', 'hatch_batch', 'sell']:
            self.assertIn(v, verbs, v)
        self.assertNotIn('upgrade_totem', verbs)
        self.assertNotIn('change_pet', verbs)

    def test_decoration_data_guard(self):
        base = Baseline(str(ROOT))
        self.assertGreaterEqual(base.decoration_blocked_count, 15)
        self.assertIn('鸮面图腾', base.decoration_names)
        self.assertNotIn('炽烈图腾', base.decoration_names)
        self.assertTrue(base.is_decoration('篝火柱', facility_type='装饰'))

    def test_gold_only_constant(self):
        base = Baseline(str(ROOT))
        self.assertEqual(base.gold_quality, '臻品')
        self.assertEqual(base.paipai['flour_dish_bases'], ['双色派派糖', '派派酥'])


if __name__ == '__main__':
    unittest.main()