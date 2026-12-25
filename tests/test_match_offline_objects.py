import copy
import json
from pathlib import Path
import tempfile
import unittest
from simulation.match_offline_objects import box_iou, main, match_documents, _load


def docs():
    meta = dict(frame_index=450, original_width=100, original_height=100)
    row = dict(id='r1', label='person', box_xyxy_original_px=[0, 0, 10, 10])
    return dict(meta, objects=[row]), dict(meta, score_threshold=.4, detections=[dict(row, id=1, score=.9)])


class MatchingTests(unittest.TestCase):
    def test_known_iou(self):
        self.assertEqual(box_iou([0,0,10,10], [5,0,15,10]), 1/3)
        self.assertEqual(box_iou([0,0,10,10], [10,0,20,10]), 0)

    def test_exact_and_no_mutation(self):
        r,p=docs(); before=copy.deepcopy((r,p)); out=match_documents(r,p)
        self.assertEqual(out['matches'][0]['iou'],1)
        self.assertEqual((r,p),before)
        self.assertFalse(out['full_frame_precision_recall_computed'])

    def test_score_order_one_to_one(self):
        r,p=docs(); p['detections'].append(dict(p['detections'][0],id=2,score=.99))
        out=match_documents(r,p)
        self.assertEqual(out['matches'][0]['prediction_id'],2)
        self.assertEqual(out['prediction_ids_outside_selected_matches'],[1])
        r,p=docs(); r['objects'].append(dict(r['objects'][0],id='r2'))
        self.assertEqual(match_documents(r,p)['unmatched_reference_ids'],['r2'])

    def test_class_and_inclusive_threshold(self):
        r,p=docs(); p['detections'][0].update(score=.4,box_xyxy_original_px=[0,0,20,10])
        self.assertEqual(match_documents(r,p)['matched_reference_count'],1)
        p['detections'][0]['label']='car'
        self.assertEqual(match_documents(r,p)['matched_reference_count'],0)

    def test_empty_and_deferred(self):
        r,p=docs(); r['objects']=[]; r['deferred_objects']=['ignored']
        self.assertEqual(match_documents(r,p)['reference_count'],0)
        p['detections']=[]
        self.assertEqual(match_documents(r,p)['eligible_prediction_count'],0)

    def test_mismatched_metadata(self):
        for key in ('frame_index','original_width','original_height'):
            r,p=docs(); p[key]+=1
            with self.subTest(key=key), self.assertRaises(ValueError): match_documents(r,p)

    def test_bad_boxes(self):
        for box in ([0,0,0,10],[-1,0,10,10],[0,0,101,10],[0,0,float('nan'),10],[False,0,10,10]):
            r,p=docs(); r['objects'][0]['box_xyxy_original_px']=box
            with self.subTest(box=box), self.assertRaises(ValueError): match_documents(r,p)

    def test_bad_ids_scores_and_thresholds(self):
        r,p=docs(); p['detections'].append(copy.deepcopy(p['detections'][0]))
        with self.assertRaises(ValueError): match_documents(r,p)
        for score in (True,float('inf'),-.1,1.1):
            r,p=docs(); p['detections'][0]['score']=score
            with self.subTest(score=score),self.assertRaises(ValueError): match_documents(r,p)
        r,p=docs()
        with self.assertRaises(ValueError): match_documents(r,p,score_threshold=.3)
        with self.assertRaises(ValueError): match_documents(r,p,iou_threshold=float('nan'))

    def test_ties_and_duplicate_json_keys(self):
        r,p=docs(); p['detections'].append(dict(p['detections'][0],id=2))
        self.assertEqual(match_documents(r,p)['matches'][0]['prediction_id'],1)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'bad.json'; path.write_text('{"x":0,"x":1}')
            with self.assertRaises(ValueError): _load(path)

    def test_nonstandard_json_constants_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bad.json"
            for token in ("NaN", "Infinity", "-Infinity"):
                path.write_text('{"status":' + token + '}', encoding="utf-8")
                with self.subTest(token=token), self.assertRaisesRegex(
                    ValueError, "Non-standard JSON constant"
                ):
                    _load(path)

    def test_serialization_failure_leaves_no_output_and_allows_retry(self):
        r, p = docs()
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            rp, pp, out = (
                folder / "r.json", folder / "p.json", folder / "out.json"
            )
            rp.write_text(
                json.dumps(r)[:-1] + ', "status": 1e999}', encoding="utf-8"
            )
            pp.write_text(json.dumps(p), encoding="utf-8")
            args = [str(rp), str(pp), "--output", str(out)]
            with self.assertRaises(SystemExit) as caught:
                main(args)
            self.assertEqual(caught.exception.code, 1)
            self.assertFalse(out.exists())

            rp.write_text(json.dumps(r), encoding="utf-8")
            self.assertEqual(main(args), 0)
            self.assertTrue(out.is_file())

    def test_cli_and_no_overwrite(self):
        r,p=docs()
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder); rp=folder/'r.json'; pp=folder/'p.json'; out=folder/'out.json'
            rp.write_text(json.dumps(r)); pp.write_text(json.dumps(p))
            args=[str(rp),str(pp),'--output',str(out)]
            self.assertEqual(main(args),0); before=out.read_bytes()
            with self.assertRaises(SystemExit) as caught: main(args)
            self.assertEqual(caught.exception.code,1); self.assertEqual(out.read_bytes(),before)

if __name__=='__main__': unittest.main()
