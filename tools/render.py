from pathlib import Path
import tempfile,subprocess,re,shutil,os
root=Path(__file__).resolve().parents[1]
dst=root/"docs/images"
dst.mkdir(exist_ok=True,parents=True)
bin=os.environ.get("CHROME_HEADLESS_SHELL","chrome-headless-shell")
with tempfile.TemporaryDirectory() as td:
 d=Path(td)
 shutil.copy(root/"custom_components/evohome_controller/week.js",d)
 for name,image in [("schedule","weekly-schedule"),("settings","settings")]:
  page=d/"index.html"
  shutil.copy(root/("tools/"+name+"-demo.html"),page)
  args=[bin,"--disable-gpu","--virtual-time-budget=1200","--lang=en-GB","--user-data-dir="+td+"/profile"]
  output=subprocess.check_output(args+["--window-size=1120,980","--dump-dom",page.as_uri()],text=True)
  metrics=re.search("<title>([^<]*)</title>",output).group(1)
  print(name,metrics,flush=True)
  assert "true_true" in metrics
  height=int(float(metrics.split("_")[-1]))+20
  assert 400<height<1800
  subprocess.run(args+["--window-size=1120,"+str(height),"--screenshot="+str(dst/(image+".png")),page.as_uri()],check=True)
