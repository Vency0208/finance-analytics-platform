"""Run against a disposable local workspace, never the user's ledger."""
from pathlib import Path
import os,sys,subprocess,tempfile,time,urllib.request
from playwright.sync_api import sync_playwright
from pypdf import PdfReader
base='http://127.0.0.1:8521'
def run():
    with sync_playwright() as w:
        browser=w.chromium.launch(channel='msedge',headless=True)
        page=browser.new_page(viewport={'width':1440,'height':940})
        page.set_default_timeout(28000)
        def click(label):
            page.get_by_role('button',name=label).first.click()
            page.wait_for_timeout(1200)
        def see(t):
            page.get_by_text(t,exact=False).first.wait_for()
        try:
            page.goto(base)
            see('本月解读')
            click('带入定价模拟')
            page.get_by_label('下月企业目标经营利润（元）',exact=True).first.fill('80000')
            page.keyboard.press('Enter')
            see('保存方案并生成月报')
            click('保存方案并生成月报')
            see('下载一页月报')
            with page.expect_download() as dl:click('下载一页月报')
            path=Path('local/验收_经营月报.html').resolve()
            path.parent.mkdir(exist_ok=True)
            dl.value.save_as(path)
            assert '80,000.00' in path.read_text(encoding='utf-8')
            tab=browser.new_page();tab.goto(path.as_uri())
            tab.pdf(path=str(path.with_suffix('.pdf')),format='A4',prefer_css_page_size=True)
            assert len(PdfReader(path.with_suffix('.pdf')).pages)==1
            print('report OK',flush=True)
            click('数据导入中心')
            page.get_by_text('标准八表与交易核对',exact=True).first.click()
            see('导入业务工作簿')
            up=page.locator('input[type=file]').first
            up.set_input_files('samples/新增月份_2027-01.xlsx')
            see('确认启用以上数据')
            page.get_by_text('已核对差异与利润影响',exact=False).first.click()
            click('确认启用以上数据')
            see('本月解读')
            see('2027-01')
            print('import OK',flush=True)
            click('数据导入中心')
            page.get_by_text('标准八表与交易核对',exact=True).first.click()
            page.locator('input[type=file]').first.set_input_files('samples/新增月份_2027-01.xlsx')
            see('所有记录均已存在')
            print('repeat OK',flush=True)
        except Exception:
            print(page.locator('body').inner_text()[-950:]);raise
        finally:browser.close()

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        with open('local/accept.log','w',encoding='utf-8') as log:
            proc=subprocess.Popen([sys.executable,'-m','streamlit','run','app.py','--server.port','8521'],env=dict(os.environ,FINANCE_PUBLIC_DEMO='0',FINANCE_HOME=tmp),stdout=log,stderr=log)
            try:
                for i in range(35):
                    if proc.poll()!=None:raise RuntimeError('测试服务未启动')
                    try:urllib.request.urlopen(base+'/_stcore/health',timeout=1);break
                    except OSError:time.sleep(.5)
                run()
            finally:proc.terminate();proc.wait()
