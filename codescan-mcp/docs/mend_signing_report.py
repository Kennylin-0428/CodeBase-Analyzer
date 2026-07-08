"""逆向還原自 Mend_signing_report.exe（PyInstaller 打包、Python 3.12）。

僅供參考與稽核 —— 實際跨平台實作見 codescan_mcp/providers/whitesource.py 的 report() / _stamp()。
還原方法：pyinstxtractor-ng 解包 PyInstaller archive + xdis 反組譯 bytecode（未執行原 exe）。
原始行為摘要：
  - get_report(): 打 Mend REST API v1.4 getProjectRiskReport 取回 PDF（依 Content-Disposition 取檔名）。
  - sign(): 用 reportlab 畫當前時間字串、PyPDF2 疊到報告第 0 頁，且輸出只含第 0 頁（其餘頁丟棄）。
  - 「簽名」純粹是把時間戳「畫」在 PDF 上的浮水印式戳記，無任何密碼學/數位簽章成分。
此檔為人眼可讀的重建，部分次要細節（-u 的 help/型別、except 內訊息組法）依 bytecode 常數重建，標記於註解。
"""

import sys
import json
import os
import time
import io

import requests
from PyPDF2 import PdfFileReader, PdfFileWriter
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
import argparse

file_name = ""


def parse_args():
    parser = argparse.ArgumentParser(description="this is a script for signing timestamp on pdf ")
    parser.add_argument("-t", "--token", help="Project Token", dest="Token", type=str, required=True)
    parser.add_argument("-u", "--userKey", dest="userKey")  # help/型別細節未完整還原
    return parser.parse_args()


def get_report():
    global file_name
    args = parse_args()
    url = "https://saas.whitesourcesoftware.com/api/v1.4"
    payload = json.dumps({
        "requestType": "getProjectRiskReport",
        "userKey": args.userKey,
        "projectToken": args.Token,
    })
    headers = {"Content-Type": "application/json"}
    response = requests.request("POST", url, headers=headers, data=payload)
    try:
        # Content-Disposition: attachment; filename*=UTF-8''<name>；[2:] 去開頭兩個單引號
        name = str(response.headers.get("Content-Disposition")).split("filename*=UTF-8")[1]
        print("Report file name: " + name[2:])
        with open(name[2:], "wb") as f:
            f.write(response.content)
            file_name = name[2:]
    except Exception:
        print("Cannot get report file!")
        print("Request Response: " + str(response.content))  # 依常數重建
        json.loads(response.content)  # 取 errorMessage（依常數重建）
        sys.exit()


def sign(file_name):
    time_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time()))
    print(time_str)
    year = time.localtime().tm_year
    mon = time.localtime().tm_mon
    mday = time.localtime().tm_mday
    new_file_name = f"{year:04d}{mon:02d}{mday:02d}" + file_name
    packet = io.BytesIO()
    directory = os.path.dirname(file_name)
    can = canvas.Canvas(packet, pagesize=letter)
    can.drawString(430, 740, time_str)
    can.drawString(430, 730, directory)
    can.save()
    packet.seek(0)
    new_pdf = PdfFileReader(packet)
    existed_pdf = PdfFileReader(open(file_name, "rb"))
    output = PdfFileWriter()
    page = existed_pdf.getPage(0)
    page.mergePage(new_pdf.getPage(0))
    output.addPage(page)              # 只 add 第 0 頁 → 輸出僅含該頁
    if new_file_name == None:         # 恆為 False（字串），實務上走 else（死碼，忠實還原）
        outputStream = open("Signedtime_" + file_name, "wb")
        output.write(outputStream)
    else:
        outputStream = open(new_file_name, "wb")  # 輸出 YYYYMMDD<原檔名>
        output.write(outputStream)
    outputStream.close()


if __name__ == "__main__":
    get_report()
    sign(file_name)
