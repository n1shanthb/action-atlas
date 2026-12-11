import hashlib,json,re,subprocess
from pathlib import Path
from authentic import ROOT,UP
REV={'base':'3f31a3f9f78c642fa0035c932ccdf1ff4c5e5583','left':'05733cb0d13bbfd97adc6a9eda47b4ea3dcf04e6','right':'9d45c90a98203c46b16910b1470fead4b3ae09e4','merged':'867b917c43c32acbdcac55767e7f04334006c866'}
STUBS=r'''
static class JClassType {
  boolean extendsOverlay; JClassType(boolean v){extendsOverlay=v;}
  boolean isAssignableFrom(JClassType c){return c.extendsOverlay;}
}
static class JPrimitiveType {
  String boxed; JPrimitiveType(String b){boxed=b;}
  String getQualifiedBoxedSourceName(){return boxed;}
}
static class ReturnType {
  String name, boxed; boolean overlay;
  ReturnType(String n,String b,boolean o){name=n;boxed=b;overlay=o;}
  String getQualifiedBinaryName(){return name;}
  String getParameterizedQualifiedSourceName(){return name;}
  JClassType isClass(){return boxed==null ? new JClassType(overlay) : null;}
  JPrimitiveType isPrimitive(){return boxed!=null ? new JPrimitiveType(boxed) : null;}
}
static class JMethod {
  ReturnType t; JMethod(ReturnType r){t=r;} ReturnType getReturnType(){return t;}
}
static final String VOID_QUALIFIED_NAME="void";
static final JClassType OVERLAY_VALUE_TYPE=new JClassType(true);
public static void main(String[] args){
  Witness w=new Witness();
  for(ReturnType t: new ReturnType[]{
    new ReturnType("int","java.lang.Integer",false),
    new ReturnType("void","java.lang.Void",false),
    new ReturnType("my.OverlayRow",null,true),
    new ReturnType("java.lang.String",null,false)})
    System.out.println(t.name+"="+w.getMethodCallback(new JMethod(t)));
}
'''
def extract(pattern,path):
   return re.search(pattern,path.read_text(),re.S).group()
def run():
   files={k:UP/f'restygwt-{k}.java' for k in REV}
   assert json.loads((UP/'restygwt-compare.json').read_text())['merge_base_commit']['sha']==REV['base']
   void=extract(r'public static boolean isVoidMethod\(JMethod method\) \{.*?\n    \}',UP/'restygwt-class-base.java')
   overlay=extract(r'protected boolean isOverlayMethod\(JMethod method\) \{.*?\n    \}',UP/'restygwt-super-right.java')
   assert overlay==extract(r'protected boolean isOverlayMethod\(JMethod method\) \{.*?\n    \}',UP/'restygwt-super-merged.java')
   out={}
   for k,p in files.items():
       cb=extract(r'private String getMethodCallback\(JMethod method\) \{.*?\n    \}',p)
       f=ROOT/'extracted'/f'resty-{k}.java';f.write_text('class Witness {\n'+cb+'\n'+void+'\n'+overlay+'\n'+STUBS+'\n}')
       result=subprocess.run(['java',str(f)],capture_output=True,text=True,timeout=18)
       assert result.returncode==0,result.stderr
       out[k]=dict(l.split('=',1) for l in result.stdout.splitlines())
   git=subprocess.run(['git','merge-file','-p',*(str(files[k]) for k in ('left','base','right'))],capture_output=True)
   assert git.returncode==0 and git.stdout==files['merged'].read_bytes()
   current=out['merged']
   expectations={'int':out['left']['int'],'void':out['left']['void'],'my.OverlayRow':out['right']['my.OverlayRow'],'java.lang.String':out['base']['java.lang.String']}
   assert current==expectations,(current,expectations)
   result={'source':'https://github.com/resty-gwt/resty-gwt/commit/'+REV['merged'],'commits':REV,
    'outputs':out,'expected_composed_behavior':expectations,'expectations_exact_matches':len(expectations),'git_clean_and_byte_exact':True,
    'source_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in UP.glob('restygwt-*.java')},
    'interpretation':'Reduced Java source-launcher with stubbed GWT types executes exact selected method bodies. Stock overlay predicate excludes primitive returns (isClass null), so SAM CSV narrative primitive+OverlayCallback witness was not reproduced in the legal modeled type categories. No claim about all inputs, real GWT compiler configurations, or upstream generated integration tests.'}
   (ROOT/'restygwt-results.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
   print(json.dumps(result,indent=2))
if __name__=='__main__': run()
