import unittest
from unittest.mock import patch, Mock
from tempfile import TemporaryDirectory
from pathlib import Path
import reader_agent as r


def sample():
    return dict(title="Test", kind="论文", summary="结论", points=["要点"], map=["A → B"],
                limits="限制", sections=[dict(name=name, ranges=[dict(start=1,end=2,translation="测试")])
                for name in ["Abstract","Method","Contribution","Results"]])


class TestReader(unittest.TestCase):
    def test_links(self):
        self.assertEqual(list(r.links("[文](https://arxiv.org/pdf/2301.00123.pdf) https://a.cn/b。")),
                         ["https://arxiv.org/abs/2301.00123","https://a.cn/b"])

    def test_quotes(self):
        raw = " Test  α\n\n第二行 "
        d = sample()
        d["sections"][0]["ranges"][0]["parallel"] = [2,2]
        rows = r.build_note("a","a",[raw],d)
        self.assertIn(("quote",raw),rows)
        self.assertIn(("quote","第二行 "),rows)
        with self.assertRaises(ValueError):
            r.build_note("a","a",["only one"],d)

    def test_cached_publish(self):
        with TemporaryDirectory(dir=r.ROOT) as tmp, patch.object(r,"NOTES",Path(tmp)),              patch.object(r,"fetch",return_value=("a",["a\nb"])),              patch.object(r,"analyze",return_value=sample()) as ai:
            n = r.Notion.__new__(r.Notion)
            n.ds,n.title,n.url_field="test","名称",None
            n.request=Mock(return_value={"url":"https://example.org"})
            r.process("a",None)
            r.process("a",n)
            r.process("a",n)
            ai.assert_called_once()
            n.request.assert_called_once()
            body=n.request.call_args.args[1]
            self.assertIn("名称",body["properties"])
            self.assertEqual(body["parent"]["data_source_id"],"test")

    def test_html(self):
        resp = Mock(content="<article><p>A  <b>test</b></p><script>secret</script></article>".encode(),headers={})
        self.assertEqual(r.extract(resp)[0].strip(),"A  test")

if __name__ == "__main__":
    unittest.main()
