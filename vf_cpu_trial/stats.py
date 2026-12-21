import statistics as st,sys
for f in sys.argv[1:]:
 rows=[x.split(' ',5) for x in open(f+'.txt') if len(x.split(' ',5))==6]
 print(f,len(rows),st.median(float(x[2]) for x in rows),st.mean(float(x[3]) for x in rows),max(int(x[4]) for x in rows))
