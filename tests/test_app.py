import io, unittest, zipfile
import app as module
class GitScopeTests(unittest.TestCase):
 def setUp(self): self.client=module.app.test_client()
 def test_health(self):
  r=self.client.get("/health"); self.assertEqual(r.status_code,200); self.assertEqual(r.json["status"],"ok")
 def test_url(self):
  self.assertEqual(module.parse_url("https://github.com/pallets/flask"),("pallets","flask"))
  with self.assertRaises(ValueError): module.parse_url("https://example.com/a/b")
 def test_normalize(self): self.assertEqual(module.norm("../../src\\\\main.py"),"src/main.py")
 def test_tree(self):
  d=module.build_result("demo",[{"path":"src/main.py","size":100},{"path":"node_modules/a.js","size":999},{"path":"README.md","size":20}])
  self.assertEqual(d["file_count"],2); self.assertEqual(d["folder_count"],1); self.assertIn("Python",[x["name"] for x in d["languages"]])
 def test_zip_and_preview(self):
  b=io.BytesIO()
  with zipfile.ZipFile(b,"w") as z: z.writestr("demo/main.py","print('hello')"); z.writestr("demo/requirements.txt","flask==3.0")
  r=self.client.post("/api/analyze/zip",data={"archive":(io.BytesIO(b.getvalue()),"demo.zip")},content_type="multipart/form-data")
  self.assertEqual(r.status_code,200,r.json); d=r.json
  p=self.client.post("/api/file",json={"source":"local","path":"demo/main.py","token":d["preview_token"]})
  self.assertEqual(p.status_code,200); self.assertIn("hello",p.json["content"]); self.assertEqual(d["dependencies"][0]["count"],1)
 def test_invalid_zip(self):
  r=self.client.post("/api/analyze/zip",data={"archive":(io.BytesIO(b"nope"),"bad.zip")},content_type="multipart/form-data"); self.assertEqual(r.status_code,400)
 def test_traversal(self):
  r=self.client.post("/api/file",json={"source":"local","path":"../../etc/passwd","token":"x"}); self.assertEqual(r.status_code,400)
if __name__=="__main__": unittest.main()
