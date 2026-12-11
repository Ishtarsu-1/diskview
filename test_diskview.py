import os
import tempfile
import unittest

from diskview import human, listing, scan


class DiskviewTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        self.a = os.path.join(self.root, "a")
        self.b = os.path.join(self.a, "b")
        os.makedirs(self.b)
        for path, size in ((os.path.join(self.a, "x"), 100), (os.path.join(self.b, "y"), 50),
                           (os.path.join(self.root, "z"), 10)):
            with open(path, "wb") as f:
                f.write(b"0" * size)
        self.sizes = scan(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_folder_sizes_include_subfolders(self):
        self.assertEqual(self.sizes[self.b], 50)
        self.assertEqual(self.sizes[self.a], 150)
        self.assertEqual(self.sizes[self.root], 160)

    def test_listing_is_biggest_first(self):
        d = listing(self.sizes, self.root)
        self.assertEqual([(i["name"], i["size"], i["dir"]) for i in d["items"]],
                         [("a", 150, True), ("z", 10, False)])
        self.assertIsNone(d["parent"])
        self.assertEqual(listing(self.sizes, self.a)["parent"], self.root)
        self.assertGreater(d["disk"]["total"], 0)
        self.assertLessEqual(d["disk"]["free"], d["disk"]["total"])

    def test_cannot_open_unscanned_paths(self):
        for path in (os.path.dirname(self.root), os.path.join(self.root, ".."), "/etc"):
            with self.assertRaises(KeyError):
                listing(self.sizes, path)

    def test_human(self):
        self.assertEqual(human(512), "512 B")
        self.assertEqual(human(1536), "1.5 KB")
        self.assertEqual(human(3 * 1024**3), "3.0 GB")


if __name__ == "__main__":
    unittest.main()
