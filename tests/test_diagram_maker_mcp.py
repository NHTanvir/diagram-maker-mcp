import tempfile
import unittest
from pathlib import Path

import diagram_maker_mcp as m


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = temp.name

    def file(self, name, text):
        path = Path(self.folder) / name
        path.write_text(text)
        return str(path)


SQL = """
-- shop
CREATE TABLE customer (id INTEGER PRIMARY KEY, name VARCHAR(50) NOT NULL);
/* orders,
   one per sale */
CREATE TABLE IF NOT EXISTS `purchase` (
    id INT, price DECIMAL(10, 2), customer_id INT REFERENCES customer (id),
    PRIMARY KEY (id)
) ENGINE=InnoDB;
"""


class DiagramTest(Base):
    def test_classes(self):
        self.file("a.py", "class A:\n    def go(self): pass\n\nclass B(A): pass\n")
        self.file("bad.py", "class (")
        text = m.class_diagram(self.folder)
        self.assertIn("A <|-- B", text)
        self.assertIn("A : go()", text)

    def test_tables(self):
        text = m.table_diagram(self.file("a.sql", SQL))
        self.assertIn("customer ||--o{ purchase : has", text)
        self.assertIn("DECIMAL price", text)
        self.assertNotIn("PRIMARY", text)

    def test_folder(self):
        self.file("a.txt", "")
        self.assertIn('["a.txt"]', m.folder_diagram(self.folder))
        self.assertNotIn("a.txt", m.folder_diagram(self.folder, 0))


class ProtocolTest(unittest.TestCase):
    def test_tools_are_listed(self):
        tools = m.handle({"id": 1, "method": "tools/list"})["result"]["tools"]
        self.assertEqual({tool["name"] for tool in tools}, set(m.TOOLS))

    def test_bad_arguments_are_reported(self):
        for name in m.TOOLS:
            result = m.handle({"id": 1, "method": "tools/call",
                               "params": {"name": name}})["result"]
            self.assertTrue(result["isError"])


if __name__ == "__main__":
    unittest.main()
