import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from docx import Document
import build
import proposal
import quote_transfer
import rmr_quotes


class RMRQuoteTests(unittest.TestCase):
    def test_document_and_transfer(self):
        job = {'quote_type': 'rmr', 'proposal': {'for': 'RMR customer'},
               'rmr_quote': {'original_pricing': 'Standard: $1,200/year',
                             'updated_pricing': 'Standard: $1,440/year',
                             'alternate_levels': 'Basic: $900/year\nPremium: $1,800/year'},
               'total': '999', 'gate_summary': ['Unrelated install']}
        encoded = quote_transfer.export_quote(job)
        self.assertEqual(json.loads(encoded)['version'], 5)
        self.assertEqual(quote_transfer.import_quote(encoded), job)
        doc = build.build_doc(job, {}, {})
        self.assertIsNone(doc['total'])
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'rmr.docx'
            proposal.build_proposal(doc, path)
            output = Document(path)
            text = '\n'.join([p.text for p in output.paragraphs] +
                             [c.text for t in output.tables for r in t.rows for c in r.cells])
            for key, label in rmr_quotes.FIELDS:
                self.assertIn(label, text)
                for line in job['rmr_quote'][key].splitlines():
                    self.assertIn(line, text)
            for note in rmr_quotes.OPENING_NOTES:
                self.assertIn(note, text)
            self.assertIn(rmr_quotes.TAX_NOTE, text)
            xml = output.element.xml
            self.assertLess(xml.index('Alternate software levels available to you:'), xml.index(rmr_quotes.TAX_NOTE))
            self.assertLess(xml.index('This quote &amp; prices'), xml.index('Original annual pricing:'))
            self.assertNotIn('Unrelated install', text)
            self.assertNotIn('WE PROPOSE TO FURNISH', text)

    def test_section_prices_codes_and_custom_headings(self):
        sections = [{'title': label, 'amount': '1200', 'lines': []} for _, label in rmr_quotes.FIELDS]
        sections[0]['title'] = 'Original subscription:'
        sections[0]['lines'] = [{'code': 'RMR', 'sheet': 'Access', 'qty': None, 'amount': '300'},
                                {'text': 'Edited description', 'amount': '400', 'leftnote': True}]
        job = {'quote_type': 'rmr', 'proposal': {'for': 'Test'}, 'rmr_quote': {'sections': sections}}
        encoded = quote_transfer.export_quote(job)
        self.assertEqual(json.loads(encoded)['version'], 6)
        self.assertEqual(quote_transfer.import_quote(encoded), job)
        index = {'RMR': [('Access', {'description': 'Software subscription'})]}
        doc = build.build_doc(job, {}, index)
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'rmr.docx'
            proposal.build_proposal(doc, path)
            output = Document(path)
            table = next(t for t in output.tables if t.cell(0, 0).text == 'Original subscription:')
            self.assertIn('$ 1200', table.cell(0, 1).text)
            self.assertIn('Software subscription', table.cell(1, 0).text)
            self.assertIn('300', table.cell(1, 1).text)
            self.assertIn('Edited description', table.cell(2, 0).text)
            self.assertIn('400', table.cell(2, 1).text)

    def test_blank_and_invalid_details(self):
        self.assertEqual(len(build.build_doc({'quote_type': 'rmr'}, {}, {})['rmr_quote']['sections']), 3)
        for value in ([], {'original_pricing': 1200}, {'alternate_levels': 'x' * 10001}):
            with self.assertRaises(ValueError):
                quote_transfer.export_quote({'quote_type': 'rmr', 'proposal': {'for': 'Test'}, 'rmr_quote': value})


if __name__ == '__main__':
    unittest.main()
