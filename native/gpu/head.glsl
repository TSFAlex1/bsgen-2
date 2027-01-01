#version 450
#extension GL_EXT_shader_16bit_storage : require
#extension GL_EXT_shader_explicit_arithmetic_types_float16 : require
layout(local_size_x = 64) in;
layout(constant_id = 0) const uint B = 1;  // rows that are written at the same time
layout(constant_id = 1) const uint N = 4;
layout(constant_id = 2) const uint M = 4;
layout(constant_id = 3) const uint MODE = 0;
layout(constant_id = 4) const uint CAP = 4;
layout(constant_id = 5) const uint D4 = 16;  // numbers of one head, in fours
layout(std430, binding = 0) readonly buffer W_ { f16vec4 W[]; };
layout(std430, binding = 1) readonly buffer I_ { f16vec4 I[]; };
layout(std430, binding = 2) buffer O_ { f16vec4 O[]; };
layout(std430, binding = 3) buffer X_ { float X[]; };
layout(std430, binding = 4) readonly buffer P_ { uint pos; };
