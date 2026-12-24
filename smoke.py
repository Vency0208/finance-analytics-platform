from playwright.sync_api import sync_playwright
import sys
with sync_playwright() as w:
 b=w.chromium.launch(channel='msedge',headless=True)
 p=b.new_page(viewport={'width':1440,'height':940})
 p.on('pageerror',lambda e:print(str(e)[:300]))
 p.goto('http://127.0.0.1:8518')
 p.wait_for_timeout(4500)
 def check(name):
    p.wait_for_timeout(1400)
    print(name,p.locator('body').inner_text()[-420:],flush=True)
    p.screenshot(path='local/'+name+'.png')
    assert not p.locator('[data-testid=stException]').count()
 check('main')
 for name,label in [('data','数据导入中心'),('mi','小米经营分析'),('price','定价模拟'),('report','管理月报')]:
    p.get_by_role('button',name=label).first.click(timeout=5000)
    check(name)
    if name=='price':
        p.get_by_label('下月企业目标经营利润（元）',exact=True).first.fill('80000',timeout=5000)
        p.keyboard.press('Enter');check('goal')
 b.close()
