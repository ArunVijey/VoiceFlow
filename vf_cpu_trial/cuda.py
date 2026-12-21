from pathlib import Path
s=Path('compare.py').read_text().replace("model+'.log'","'cuda.log'")
s=s.replace('exec(source)',"""source=source.replace("str(Path('runner/llama-server.exe').resolve())",repr(str(Path('gpu/llama-server.exe').resolve()))).replace("'-ngl','0'","'-ngl','99'").replace('proc=psutil.Process(p.pid)',"proc=psutil.Process(p.pid);Path('gpu.pid').write_text(str(p.pid))").replace('time.sleep(2)','time.sleep(10)')
exec(source)""")
exec(s)
