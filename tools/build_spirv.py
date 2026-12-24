"""Build Khronos command-line tools from pinned source ZIPs on MinGW, without CMake."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import subprocess,sys,re,hashlib,os
b=Path('build')
src=b/'SPIRV-Tools-2025.2'
hdr=b/'SPIRV-Headers-aa6cef192b8e693916eb713e7a9ccadf06062ceb/include'
g=hdr/'spirv/unified1'
out=b/'spvtools'
out.mkdir(exist_ok=True)
for name,sha in [('spirvtools.zip','FBFC8DE0BD6B08146CB1DB195E9F57D30E355E03F387123E92E2D3593099324C'),
                 ('spirvh.zip','21DCA5E50660B95E2A3319A241116613F93259FFF38855B6EE1F21F31EBA9ED1')]:
    assert hashlib.sha256((b/name).read_bytes()).hexdigest().upper()==sha
def run(*args):
    subprocess.run(list(map(str,args)),check=True)
def generate(script,*args):
    run(sys.executable,src/'utils'/f'{script}.py',*args)
def grammar(**kwargs):
    generate('generate_grammar_tables',*[f'--{k.replace("_","-")}={v}' for k,v in kwargs.items()])
debug=g/'extinst.debuginfo.grammar.json'
cl=g/'extinst.opencl.debuginfo.100.grammar.json'
vk=g/'extinst.nonsemantic.shader.debuginfo.100.grammar.json'
grammar(spirv_core_grammar=g/'spirv.core.grammar.json',extinst_debuginfo_grammar=debug,extinst_cldebuginfo100_grammar=cl,
        core_insts_output=out/'core.insts-unified1.inc',operand_kinds_output=out/'operand.kinds-unified1.inc',
        extension_enum_output=out/'extension_enum.inc',enum_string_mapping_output=out/'enum_string_mapping.inc')
grammar(extinst_glsl_grammar=g/'extinst.glsl.std.450.grammar.json',glsl_insts_output=out/'glsl.std.450.insts.inc')
grammar(extinst_opencl_grammar=g/'extinst.opencl.std.100.grammar.json',opencl_insts_output=out/'opencl.std.insts.inc')
for vendor,prefix in re.findall(r'spvtools_vendor_tables\("([^"]+)" "[^"]+" "([^"]*)"\)',(src/'source/CMakeLists.txt').read_text()):
    grammar(extinst_vendor_grammar=g/f'extinst.{vendor}.grammar.json',vendor_insts_output=out/f'{vendor}.insts.inc',vendor_operand_kind_prefix=prefix)
for name,f in [('DebugInfo',debug),('OpenCLDebugInfo100',cl),('NonSemanticShaderDebugInfo100',vk)]:
    generate('generate_language_headers',f'--extinst-grammar={f}',f'--extinst-output-path={out/name}.h')
generate('generate_registry_tables',f'--xml={hdr}/spirv/spir-v.xml',f'--generator-output={out}/generators.inc')
os.environ['FORCED_BUILD_VERSION_DESCRIPTION']='local v2025.2'
generate('update_build_version',src/'CHANGES',out/'build-version.inc')
def compile_unit(path):
    obj=out/('_'.join(path.relative_to(src).parts)+'.o')
    if not obj.exists() or obj.stat().st_mtime<path.stat().st_mtime:
        run('g++','-std=c++17','-O0','-DNDEBUG','-DSPIRV_WINDOWS','-I',src,'-I',src/'include','-I',hdr,'-I',out,'-c',path,'-o',obj)
    return obj
files=[f for sub in ['source','source/util','source/val','tools/util','tools'] for f in (src/sub).glob('*.cpp') if f.name!='pch_source.cpp']
with ThreadPoolExecutor(5) as pool:
    objects=list(pool.map(compile_unit,files))
for tool in ['val','dis','as']:
    binary=out/f'spirv-{tool}.exe'
    run('g++','-static',compile_unit(src/f'tools/{tool}/{tool}.cpp'),*objects,'-o',binary)
    run(binary,'--version')
