from amd_compute import p,lower,Path
from array import array
work=Path('build/amd-fixture')
work.mkdir(exist_ok=True)
src=work/'fixture.spv'
asm=work/'fixture.spvasm'
asm.write_text("OpCapability Shader\nOpCapability RayTracingKHR\nOpExtension \"SPV_KHR_ray_tracing\"\nOpMemoryModel Logical GLSL450\nOpEntryPoint RayGenerationKHR %main \"main\" %id %out %tlas %payload\nOpDecorate %id BuiltIn LaunchIdKHR\nOpDecorate %out DescriptorSet 0\nOpDecorate %out Binding 0\nOpDecorate %tlas DescriptorSet 0\nOpDecorate %tlas Binding 1\nOpDecorate %array ArrayStride 4\nOpMemberDecorate %block 0 Offset 0\nOpDecorate %block Block\nOpDecorate %payload Location 0\n%void = OpTypeVoid\n%func = OpTypeFunction %void\n%u = OpTypeInt 32 0\n%v3 = OpTypeVector %u 3\n%pin = OpTypePointer Input %v3\n%id = OpVariable %pin Input\n%array = OpTypeRuntimeArray %u\n%block = OpTypeStruct %array\n%pout = OpTypePointer StorageBuffer %block\n%out = OpVariable %pout StorageBuffer\n%pword = OpTypePointer StorageBuffer %u\n%as = OpTypeAccelerationStructureKHR\n%pas = OpTypePointer UniformConstant %as\n%tlas = OpVariable %pas UniformConstant\n%pray = OpTypePointer RayPayloadKHR %u\n%payload = OpVariable %pray RayPayloadKHR\n%zero = OpConstant %u 0\n%mask = OpConstant %u 255\n%base = OpConstant %u 1234\n%f = OpTypeFloat 32\n%f3 = OpTypeVector %f 3\n%f0 = OpConstant %f 0\n%f1 = OpConstant %f 1\n%origin = OpConstantComposite %f3 %f0 %f0 %f0\n%dir = OpConstantComposite %f3 %f0 %f0 %f1\n%main = OpFunction %void None %func\n%entry = OpLabel\n%vec = OpLoad %v3 %id\n%i = OpCompositeExtract %u %vec 0\n%scene = OpLoad %as %tlas\nOpStore %payload %mask\nOpTraceRayKHR %scene %zero %mask %zero %zero %zero %origin %f0 %dir %f1 %payload\n%hit = OpLoad %u %payload\n%a = OpIAdd %u %base %i\n%result = OpIAdd %u %a %hit\n%dest = OpAccessChain %pword %out %zero %i\nOpStore %dest %result\nOpReturn\nOpFunctionEnd\n")
try:
 p.call('as','--target-env','vulkan1.3',asm,'-o',src)
 p.call('val','--target-env','vulkan1.3',src)
 result=lower(src,work)
 print(result)
 assert result=='RayGenerationKHR PASS'
 words=array('I',(work/'in.spv').read_bytes())
 (work/'fixture.hpp').write_text('constexpr uint32_t code[]={'+','.join(map(str,words))+'};')
 print('Compute shader bytes:',len(words)*4)
except Exception as e:
 print(getattr(e,'stderr',str(e))[:500])
 raise
