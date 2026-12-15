import unittest
from vocab_format import convert,ruby_back
class VocabFormatTests(unittest.TestCase):
    def test_kana_and_symbols(self):
        for word,reading in [('わたし','watashi'),('テレビ','terebi'),('CD','shii dii')]:
            self.assertEqual(convert(word,reading+'\nမြန်မာ'),('မြန်မာ',word))
    def test_ruby(self):
        for word,reading,html in [('食べます','tabemasu','<ruby>食<rt>た</rt></ruby>べます'),('男の人','otoko no hito','<ruby>男<rt>おとこ</rt></ruby>の<ruby>人<rt>ひと</rt></ruby>'),('金曜日','kinyoubi','<ruby>金曜日<rt>きんようび</rt></ruby>'),('1日','tsuitachi','<ruby>1日<rt>ついたち</rt></ruby>'),('消しゴム','keshigomu','<ruby>消<rt>け</rt></ruby>しゴム'),('～分','~fun / ~pun','～<ruby>分<rt>ふん / ぷん</rt></ruby>')]:
            front,back=convert(word,reading+'\nမြန်မာ')
            self.assertEqual(str(ruby_back(back)),html)
            self.assertIsNone(convert(front,back))
    def test_html_escaped(self):
        self.assertIn('&lt;script&gt;',str(ruby_back('<script>')))
