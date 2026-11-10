"""CSV and OFX/QFX exports from several banks (synthetic examples in each bank's layout)."""

import time
import unittest
from decimal import Decimal as D

from agent.importers import ImportError_, detect, parse_csv, parse_ofx

CHASE_CHECKING = b"""Details,Posting Date,Description,Amount,Type,Balance,Check or Slip #
DEBIT,10/28/2026,"TRADER JOE S #123 BERKELEY CA",-45.10,DEBIT_CARD,2310.55,,
CREDIT,10/25/2026,"ACME CORP PAYROLL PPD ID: 123",3650.00,ACH_CREDIT,2355.65,,
DEBIT,10/20/2026,"Zelle payment to A FRIEND JPM99",-30.00,QUICKPAY_DEBIT,-1294.35,,
"""

AMEX_CARD = b"""Date,Description,Amount
10/03/2026,BLUE BOTTLE COFFEE OAKLAND CA,6.50
10/05/2026,UNITED AIRLINES 0162345 HOUSTON TX,412.30
10/09/2026,AUTOPAY PAYMENT - THANK YOU,-418.80
10/11/2026,WHOLEFDS BRK 10006,58.21
"""

CAPITAL_ONE = b"""Transaction Date,Posted Date,Card No.,Description,Category,Debit,Credit
2026-10-02,2026-10-03,1234,NETFLIX.COM,Entertainment,15.49,
2026-10-07,2026-10-07,1234,CAPITAL ONE AUTOPAY PYMT,Payment/Credit,,200.00
2026-10-09,2026-10-10,1234,SAFEWAY #1897,Groceries,"1,034.20",
"""

WELLS_NO_HEADER = b""""10/01/2026","-12.75","*","","SQ *BLUE BOTTLE"
"10/02/2026","1500.00","*","","MOBILE DEPOSIT"
"10/04/2026","(89.99)","*","","COMCAST CABLE"
"""

MORGAN_STANLEY = b"""Morgan Stanley Activity Export
Account: CashPlus ****4321

Activity Date,Transaction Date,Activity,Description,Amount($)
10/01/2026,10/01/2026,Funds Transferred,TRANSFER FROM BROKERAGE,"5,000.00"
10/03/2026,10/03/2026,Debit Card,WHOLE FOODS MARKET,-123.45
10/06/2026,10/06/2026,Bill Payment,PG&E ONLINE,-88.10
Total,,,,"4,788.45"
"""

DAY_FIRST = b"""Data,Descricao,Valor
25/10/2026,Mercado Zona Sul,-120.50
03/11/2026,PIX recebido,300.00
"""

OFX_SGML_CHECKING = b"""OFXHEADER:100
DATA:OFXSGML
VERSION:102

<OFX><SIGNONMSGSRSV1><SONRS><FI><ORG>Wells Fargo<FID>3000</FI></SONRS></SIGNONMSGSRSV1>
<BANKMSGSRSV1><STMTTRNRS><STMTRS><CURDEF>USD
<BANKACCTFROM><BANKID>121000248<ACCTID>000123456789<ACCTTYPE>CHECKING</BANKACCTFROM>
<BANKTRANLIST><DTSTART>20261001<DTEND>20261031
<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20261005120000<TRNAMT>-45.10<FITID>1<NAME>TRADER JOE S<MEMO>BERKELEY CA
<STMTTRN><TRNTYPE>CREDIT<DTPOSTED>20261015<TRNAMT>3650.00<FITID>2<NAME>ACME PAYROLL
</BANKTRANLIST><LEDGERBAL><BALAMT>2310.55<DTASOF>20261031</LEDGERBAL></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>
"""

OFX_XML_CARD = b"""<?xml version="1.0" encoding="UTF-8"?>
<?OFX OFXHEADER="200" VERSION="220"?>
<OFX><SIGNONMSGSRSV1><SONRS><FI><ORG>Chase</ORG></FI></SONRS></SIGNONMSGSRSV1>
<CREDITCARDMSGSRSV1><CCSTMTTRNRS><CCSTMTRS><CURDEF>USD</CURDEF>
<CCACCTFROM><ACCTID>4111222233334444</ACCTID></CCACCTFROM>
<BANKTRANLIST><DTSTART>20261001</DTSTART><DTEND>20261031</DTEND>
<STMTTRN><TRNTYPE>DEBIT</TRNTYPE><DTPOSTED>20261003</DTPOSTED><TRNAMT>-6.50</TRNAMT><FITID>a</FITID><NAME>BLUE BOTTLE</NAME></STMTTRN>
<STMTTRN><TRNTYPE>CREDIT</TRNTYPE><DTPOSTED>20261009</DTPOSTED><TRNAMT>418.80</TRNAMT><FITID>b</FITID><NAME>PAYMENT THANK YOU</NAME></STMTTRN>
</BANKTRANLIST><LEDGERBAL><BALAMT>-1250.00</BALAMT><DTASOF>20261031</DTASOF></LEDGERBAL></CCSTMTRS></CCSTMTTRNRS></CREDITCARDMSGSRSV1></OFX>
"""

OFX_INVEST = b"""OFXHEADER:100
<OFX><INVSTMTMSGSRSV1><INVSTMTTRNRS><INVSTMTRS><CURDEF>USD</INVSTMTRS></INVSTMTTRNRS></INVSTMTMSGSRSV1></OFX>
"""


def amounts(rows):
    return [r["amount"] for r in rows]


class TestCSV(unittest.TestCase):
    def test_chase_checking(self):
        rows = parse_csv(CHASE_CHECKING, "checking")
        self.assertEqual(amounts(rows), [D("-45.10"), D("3650.00"), D("-30.00")])
        self.assertEqual(rows[0]["date"], "2026-10-28")
        self.assertTrue(rows[0]["description"].startswith("TRADER JOE"))

    def test_amex_charges_positive_are_flipped(self):
        rows = parse_csv(AMEX_CARD, "credit_card")
        self.assertEqual(amounts(rows), [D("-6.50"), D("-412.30"), D("418.80"), D("-58.21")])

    def test_capital_one_debit_credit_columns(self):
        rows = parse_csv(CAPITAL_ONE, "credit_card")
        self.assertEqual(amounts(rows), [D("-15.49"), D("200.00"), D("-1034.20")])
        self.assertEqual(rows[0]["date"], "2026-10-02")   # transaction date, not posted date
        self.assertEqual(rows[0]["description"], "NETFLIX.COM")

    def test_wells_fargo_without_header(self):
        rows = parse_csv(WELLS_NO_HEADER, "checking")
        self.assertEqual(amounts(rows), [D("-12.75"), D("1500.00"), D("-89.99")])
        self.assertEqual(rows[2]["description"], "COMCAST CABLE")

    def test_morgan_stanley_preamble_and_total_line(self):
        rows = parse_csv(MORGAN_STANLEY, "checking")
        self.assertEqual(amounts(rows), [D("5000.00"), D("-123.45"), D("-88.10")])
        self.assertEqual(rows[1]["description"], "WHOLE FOODS MARKET")

    def test_day_first_dates(self):
        rows = parse_csv(DAY_FIRST, "checking")
        self.assertEqual([r["date"] for r in rows], ["2026-10-25", "2026-11-03"])

    def test_refusals(self):
        with self.assertRaises(ImportError_):
            parse_csv(CHASE_CHECKING, "brokerage")
        with self.assertRaises(ImportError_):
            parse_csv(b"hello,world\nfoo,bar\n", "checking")
        with self.assertRaises(ImportError_):
            parse_csv(b"", "checking")

    def test_hostile_csv_is_fast(self):
        evil = b"Date,Description,Amount\n" + b"10/01/2026," + b"(" * 200000 + b",1.00\n"
        t0 = time.time()
        with self.assertRaises(ImportError_):
            parse_csv(evil, "checking")
        self.assertLess(time.time() - t0, 2)


class TestOFX(unittest.TestCase):
    def test_detect(self):
        self.assertEqual(detect(OFX_SGML_CHECKING), "ofx")
        self.assertEqual(detect(OFX_XML_CARD), "ofx")
        self.assertEqual(detect(b"%PDF-1.4"), "pdf")
        self.assertEqual(detect(CHASE_CHECKING), "csv")

    def test_sgml_checking(self):
        (s,) = parse_ofx(OFX_SGML_CHECKING)
        self.assertEqual((s["type"], s["acct"], s["currency"], s["institution"]), ("checking", "6789", "USD", "Wells Fargo"))
        self.assertEqual(amounts(s["rows"]), [D("-45.10"), D("3650.00")])
        self.assertEqual((s["rows"][0]["description"], s["rows"][0]["memo"]), ("TRADER JOE S", "BERKELEY CA"))
        self.assertEqual((s["balance"], s["start"], s["end"]), (D("2310.55"), "2026-10-01", "2026-10-31"))

    def test_xml_credit_card(self):
        (s,) = parse_ofx(OFX_XML_CARD)
        self.assertEqual((s["type"], s["acct"], s["institution"]), ("credit_card", "4444", "Chase"))
        self.assertEqual(amounts(s["rows"]), [D("-6.50"), D("418.80")])
        self.assertEqual(s["balance"], D("-1250.00"))

    def test_investment_statement_refused(self):
        with self.assertRaises(ImportError_):
            parse_ofx(OFX_INVEST)

    def test_hostile_ofx_is_fast(self):
        evil = b"OFXHEADER:100\n<OFX><STMTRS>" + b"<STMTTRN>" * 20000 + b"</STMTRS></OFX>"
        t0 = time.time()
        parse_ofx(evil)
        self.assertLess(time.time() - t0, 3)


if __name__ == "__main__":
    unittest.main()
