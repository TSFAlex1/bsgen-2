// The map model's step on a graphics chip, through a Vulkan driver that is opened directly. Python's side is bsgen/gpu.py.
// Everything is recorded once; a step only writes its input, hands the recording in again and waits.
#include <dlfcn.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <vulkan/vulkan.h>
#include "norm.h"
#include "lin.h"
#include "attend.h"

#define FUNCS(X) X(DestroyInstance) X(EnumeratePhysicalDevices) X(GetPhysicalDeviceProperties) X(GetPhysicalDeviceFeatures2) X(GetPhysicalDeviceMemoryProperties) \
    X(GetPhysicalDeviceQueueFamilyProperties) X(CreateDevice) X(GetDeviceQueue) X(CreateBuffer) X(DestroyBuffer) X(GetBufferMemoryRequirements) X(AllocateMemory) X(FreeMemory) \
    X(BindBufferMemory) X(MapMemory) X(CreateShaderModule) X(CreateDescriptorSetLayout) X(CreatePipelineLayout) X(CreateComputePipelines) X(DestroyPipeline) X(CreateDescriptorPool) \
    X(DestroyDescriptorPool) X(AllocateDescriptorSets) X(UpdateDescriptorSets) X(CreateCommandPool) X(DestroyCommandPool) X(AllocateCommandBuffers) X(BeginCommandBuffer) \
    X(EndCommandBuffer) X(CmdBindPipeline) X(CmdBindDescriptorSets) X(CmdDispatch) X(CmdPipelineBarrier) X(QueueSubmit) X(CreateFence) X(DestroyFence) X(ResetFences) X(WaitForFences)
#define DECL(n) static PFN_vk##n n;
FUNCS(DECL)

typedef struct { VkBuffer b; VkDeviceMemory m; void *at; uint64_t size; } Buf;
typedef struct { uint32_t layers, d, heads, ff, vocab, batch, cap, mem; } Shape;
typedef struct {
    Shape s; Buf x, logits, t, u, a, p, self, cross; VkPipeline pipes[16]; int n_pipes; VkDescriptorPool pool; VkCommandPool cmds; VkCommandBuffer cmd; VkFence fence;
} Steps;

static VkInstance inst; static VkPhysicalDevice phys; static VkDevice dev; static VkQueue queue; static uint32_t family; static VkPhysicalDeviceMemoryProperties kinds;
static VkPhysicalDeviceProperties props; static VkShaderModule mods[3]; static VkDescriptorSetLayout setl; static VkPipelineLayout layout;
static char why[256]; static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
#define FAIL(...) do { snprintf(why, sizeof why, __VA_ARGS__); return 0; } while (0)
#define OK(call) do { VkResult r_ = (call); if (r_ != VK_SUCCESS) FAIL("%.60s: %d", #call, r_); } while (0)

const char *gpu_why(void) { return why; }

/* The chip's name, or NULL. software: also a driver that computes on the processor, for tests. */
const char *gpu_open(const char *driver, int software) {
    if (dev) return props.deviceName;
    void *lib = dlopen(driver, RTLD_NOW | RTLD_LOCAL);
    if (!lib) FAIL("%s", dlerror());
    PFN_vkGetInstanceProcAddr get = (PFN_vkGetInstanceProcAddr)dlsym(lib, "vk_icdGetInstanceProcAddr");
    VkResult (*agree)(uint32_t *) = dlsym(lib, "vk_icdNegotiateLoaderICDInterfaceVersion");
    uint32_t v = 5;
    if (agree) agree(&v);
    if (!get) FAIL("not a Vulkan driver");
    PFN_vkCreateInstance make = (PFN_vkCreateInstance)get(NULL, "vkCreateInstance");
    VkApplicationInfo app = {.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO, .pApplicationName = "BSGen 2", .apiVersion = VK_API_VERSION_1_1};
    OK(make(&(VkInstanceCreateInfo){.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo = &app}, NULL, &inst));
#define LOAD(n) if (!(n = (PFN_vk##n)get(inst, "vk" #n))) FAIL("no vk" #n);
    FUNCS(LOAD)
    VkPhysicalDevice all[8]; uint32_t n = 8;
    VkResult r = EnumeratePhysicalDevices(inst, &n, all);
    if (r != VK_SUCCESS && r != VK_INCOMPLETE) FAIL("EnumeratePhysicalDevices: %d", r);
    for (uint32_t i = 0; i < n && !phys; i++) {
        GetPhysicalDeviceProperties(all[i], &props);
        if ((props.deviceType != VK_PHYSICAL_DEVICE_TYPE_CPU) != (software != 0)) phys = all[i];
    }
    if (!phys) FAIL("no graphics chip");
    VkPhysicalDevice16BitStorageFeatures half = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_16BIT_STORAGE_FEATURES};
    VkPhysicalDeviceShaderFloat16Int8Features f16 = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_FLOAT16_INT8_FEATURES, .pNext = &half};
    VkPhysicalDeviceFeatures2 f = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2, .pNext = &f16};
    GetPhysicalDeviceFeatures2(phys, &f);
    if (!half.storageBuffer16BitAccess || !f16.shaderFloat16) FAIL("%.100s can't count in 16 bits", props.deviceName);
    half = (VkPhysicalDevice16BitStorageFeatures){.sType = half.sType, .storageBuffer16BitAccess = 1};
    f16 = (VkPhysicalDeviceShaderFloat16Int8Features){.sType = f16.sType, .pNext = &half, .shaderFloat16 = 1};
    VkQueueFamilyProperties q[16]; n = 16;
    GetPhysicalDeviceQueueFamilyProperties(phys, &n, q);
    for (family = 0; family < n && !(q[family].queueFlags & VK_QUEUE_COMPUTE_BIT); family++) {}
    if (family == n) FAIL("no queue");
    GetPhysicalDeviceMemoryProperties(phys, &kinds);
    float one = 1;
    VkDeviceQueueCreateInfo qi = {.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO, .queueFamilyIndex = family, .queueCount = 1, .pQueuePriorities = &one};
    OK(CreateDevice(phys, &(VkDeviceCreateInfo){.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, .pNext = &f16, .queueCreateInfoCount = 1, .pQueueCreateInfos = &qi}, NULL, &dev));
    GetDeviceQueue(dev, family, 0, &queue);
    const uint32_t *code[] = {spv_norm, spv_lin, spv_attend}; size_t size[] = {sizeof spv_norm, sizeof spv_lin, sizeof spv_attend};
    for (int i = 0; i < 3; i++) OK(CreateShaderModule(dev, &(VkShaderModuleCreateInfo){.sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, .codeSize = size[i], .pCode = code[i]}, NULL, &mods[i]));
    VkDescriptorSetLayoutBinding b[6];
    for (int i = 0; i < 6; i++) b[i] = (VkDescriptorSetLayoutBinding){i, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1, VK_SHADER_STAGE_COMPUTE_BIT, NULL};
    OK(CreateDescriptorSetLayout(dev, &(VkDescriptorSetLayoutCreateInfo){.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO, .bindingCount = 6, .pBindings = b}, NULL, &setl));
    OK(CreatePipelineLayout(dev, &(VkPipelineLayoutCreateInfo){.sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO, .setLayoutCount = 1, .pSetLayouts = &setl}, NULL, &layout));
    return props.deviceName;
}

static int buf(Buf *o, uint64_t size) {
    o->size = size = (size + 255) & ~255ull;
    if (size > props.limits.maxStorageBufferRange) FAIL("a buffer of %llu MB is too big", (unsigned long long)size >> 20);
    OK(CreateBuffer(dev, &(VkBufferCreateInfo){.sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, .size = size, .usage = VK_BUFFER_USAGE_STORAGE_BUFFER_BIT}, NULL, &o->b));
    VkMemoryRequirements r;
    GetBufferMemoryRequirements(dev, o->b, &r);
    const VkMemoryPropertyFlags must = VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
    int best = -1, score = -1;
    for (uint32_t i = 0; i < kinds.memoryTypeCount; i++) {
        VkMemoryPropertyFlags f = kinds.memoryTypes[i].propertyFlags;
        int s = (f & VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT ? 2 : 0) + (f & VK_MEMORY_PROPERTY_HOST_CACHED_BIT ? 1 : 0);
        if (r.memoryTypeBits >> i & 1 && (f & must) == must && s > score) best = i, score = s;
    }
    if (best < 0) FAIL("no memory both sides can use");
    OK(AllocateMemory(dev, &(VkMemoryAllocateInfo){.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .allocationSize = r.size, .memoryTypeIndex = best}, NULL, &o->m));
    OK(BindBufferMemory(dev, o->b, o->m, 0));
    OK(MapMemory(dev, o->m, 0, VK_WHOLE_SIZE, 0, &o->at));
    memset(o->at, 0, size);
    return 1;
}

static void drop(Buf *o) {
    if (o->b) DestroyBuffer(dev, o->b, NULL);
    if (o->m) FreeMemory(dev, o->m, NULL);
    memset(o, 0, sizeof *o);
}

void *gpu_weights(uint64_t size) { Buf *w = calloc(1, sizeof *w); if (buf(w, size)) return w; drop(w); free(w); return NULL; }
void *gpu_at(void *w) { return ((Buf *)w)->at; }
void gpu_weights_free(void *w) { drop(w); free(w); }

static VkPipeline pipe_(Steps *g, int mod, uint32_t n, uint32_t m, uint32_t mode, uint32_t cap) {
    uint32_t c[6] = {g->s.batch, n, m, mode, cap, g->s.d / g->s.heads / 4};
    VkSpecializationMapEntry e[6];
    for (uint32_t i = 0; i < 6; i++) e[i] = (VkSpecializationMapEntry){i, i * 4, 4};
    VkSpecializationInfo si = {6, e, sizeof c, c};
    VkComputePipelineCreateInfo ci = {.sType = VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO, .layout = layout, .stage = {.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,
        .stage = VK_SHADER_STAGE_COMPUTE_BIT, .module = mods[mod], .pName = "main", .pSpecializationInfo = &si}};
    VkPipeline p = VK_NULL_HANDLE;
    if (CreateComputePipelines(dev, VK_NULL_HANDLE, 1, &ci, NULL, &p) != VK_SUCCESS) return VK_NULL_HANDLE;
    return g->pipes[g->n_pipes++] = p;
}

typedef struct { Buf *b; uint64_t at, size; } Ref;

static int put(Steps *g, VkPipeline p, Ref w, Buf *in, Buf *out, Buf *x, Ref kv, uint32_t gx, uint32_t gy) {
    VkDescriptorSet set;
    OK(AllocateDescriptorSets(dev, &(VkDescriptorSetAllocateInfo){.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO, .descriptorPool = g->pool, .descriptorSetCount = 1, .pSetLayouts = &setl}, &set));
    Ref all[6] = {w, {in, 0, in->size}, {out, 0, out->size}, {x, 0, x->size}, {&g->p, 0, g->p.size}, kv};
    VkDescriptorBufferInfo bi[6]; VkWriteDescriptorSet wr[6];
    for (int i = 0; i < 6; i++) {
        bi[i] = (VkDescriptorBufferInfo){all[i].b->b, all[i].at, all[i].size};
        wr[i] = (VkWriteDescriptorSet){.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = set, .dstBinding = i, .descriptorCount = 1, .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, .pBufferInfo = &bi[i]};
    }
    UpdateDescriptorSets(dev, 6, wr, 0, NULL);
    CmdBindPipeline(g->cmd, VK_PIPELINE_BIND_POINT_COMPUTE, p);
    CmdBindDescriptorSets(g->cmd, VK_PIPELINE_BIND_POINT_COMPUTE, layout, 0, 1, &set, 0, NULL);
    CmdDispatch(g->cmd, gx, gy, 1);
    VkMemoryBarrier mb = {.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER, .srcAccessMask = VK_ACCESS_SHADER_WRITE_BIT, .dstAccessMask = VK_ACCESS_SHADER_READ_BIT | VK_ACCESS_SHADER_WRITE_BIT | VK_ACCESS_HOST_READ_BIT};
    CmdPipelineBarrier(g->cmd, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT | VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &mb, 0, NULL, 0, NULL);
    return 1;
}

void gpu_steps_free(void *p) {
    Steps *g = p;
    for (int i = 0; i < g->n_pipes; i++) DestroyPipeline(dev, g->pipes[i], NULL);
    if (g->pool) DestroyDescriptorPool(dev, g->pool, NULL);
    if (g->cmds) DestroyCommandPool(dev, g->cmds, NULL);
    if (g->fence) DestroyFence(dev, g->fence, NULL);
    Buf *b[] = {&g->x, &g->logits, &g->t, &g->u, &g->a, &g->p, &g->self, &g->cross};
    for (int i = 0; i < 8; i++) drop(b[i]);
    free(g);
}

/* at: where in the weights each part starts, eight a layer (norm1, in_proj, out_proj, norm2, query, cross out, norm3, linear1, linear2 make nine), then norm and out */
static int record(Steps *g, Buf *w, const uint64_t *at) {
    Shape s = g->s; uint64_t B = s.batch, d = s.d, kv = 2 * 2 * (uint64_t)B * s.cap * d, mem = 2 * 2 * (uint64_t)s.mem * d;
    if (d % 64 || d % s.heads || d / s.heads % 4 || d / s.heads > 256 || 64 % (d / s.heads / 4) || s.ff % 4 || s.cap > 4096 || s.mem > 4096) FAIL("a model of this shape isn't supported");
    if (kv > props.limits.maxStorageBufferRange) FAIL("too long");
    if (!buf(&g->x, 4 * B * d) || !buf(&g->logits, 4 * B * s.vocab) || !buf(&g->t, 2 * B * d) || !buf(&g->u, 2 * B * (s.ff > 3 * d ? s.ff : 3 * d)) || !buf(&g->a, 2 * B * d) || !buf(&g->p, 16)
        || !buf(&g->self, kv * s.layers) || !buf(&g->cross, mem * s.layers)) return 0;
    uint32_t sets = s.layers * 11 + 2;
    OK(CreateDescriptorPool(dev, &(VkDescriptorPoolCreateInfo){.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO, .maxSets = sets, .poolSizeCount = 1,
        .pPoolSizes = &(VkDescriptorPoolSize){VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, sets * 6}}, NULL, &g->pool));
    OK(CreateCommandPool(dev, &(VkCommandPoolCreateInfo){.sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO, .queueFamilyIndex = family}, NULL, &g->cmds));
    OK(AllocateCommandBuffers(dev, &(VkCommandBufferAllocateInfo){.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO, .commandPool = g->cmds, .level = VK_COMMAND_BUFFER_LEVEL_PRIMARY, .commandBufferCount = 1}, &g->cmd));
    OK(CreateFence(dev, &(VkFenceCreateInfo){.sType = VK_STRUCTURE_TYPE_FENCE_CREATE_INFO}, NULL, &g->fence));
    VkPipeline norm = pipe_(g, 0, d, d, 0, 0), qkv = pipe_(g, 1, d, 3 * d, 0, 1), past = pipe_(g, 2, d, 0, 0, s.cap), add = pipe_(g, 1, d, d, 2, 1), query = pipe_(g, 1, d, d, 0, 1),
        hear = pipe_(g, 2, d, s.mem, 1, s.mem), up = pipe_(g, 1, d, s.ff, 1, 1), down = pipe_(g, 1, s.ff, d, 2, 1), out = pipe_(g, 1, d, s.vocab, 3, 0);
    if (g->n_pipes != 9) FAIL("the driver couldn't build the programs");
    OK(BeginCommandBuffer(g->cmd, &(VkCommandBufferBeginInfo){.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO}));
    Ref none = {&g->a, 0, g->a.size};
#define G(n) (((n) + 63) / 64)
#define WT(i) (Ref){w, at[i], at[(i) + 1] - at[i]}
#define DO(...) if (!put(g, __VA_ARGS__)) return 0;
    for (uint32_t l = 0; l < s.layers; l++, at += 9) {
        DO(norm, WT(0), &g->a, &g->t, &g->x, none, B, 1)
        DO(qkv, WT(1), &g->t, &g->u, &g->x, none, G(3 * d), 1)
        DO(past, WT(0), &g->u, &g->a, &g->x, ((Ref){&g->self, kv * l, kv}), s.heads, B)
        DO(add, WT(2), &g->a, &g->t, &g->x, none, G(d), 1)
        DO(norm, WT(3), &g->a, &g->t, &g->x, none, B, 1)
        DO(query, WT(4), &g->t, &g->u, &g->x, none, G(d), 1)
        DO(hear, WT(0), &g->u, &g->a, &g->x, ((Ref){&g->cross, mem * l, mem}), s.heads, B)
        DO(add, WT(5), &g->a, &g->t, &g->x, none, G(d), 1)
        DO(norm, WT(6), &g->a, &g->t, &g->x, none, B, 1)
        DO(up, WT(7), &g->t, &g->u, &g->x, none, G(s.ff), 1)
        DO(down, WT(8), &g->u, &g->t, &g->x, none, G(d), 1)
    }
    DO(norm, WT(0), &g->a, &g->t, &g->x, none, B, 1)
    DO(out, WT(1), &g->t, &g->a, &g->logits, none, G(s.vocab), 1)
    OK(EndCommandBuffer(g->cmd));
    return 1;
}

void *gpu_steps(void *weights, const uint64_t *at, const uint32_t *shape) {
    Steps *g = calloc(1, sizeof *g);
    memcpy(&g->s, shape, sizeof g->s);
    if (record(g, weights, at)) return g;
    gpu_steps_free(g);
    return NULL;
}

void *gpu_part(void *p, int which) { Steps *g = p; Buf *b[] = {&g->x, &g->logits, &g->self, &g->cross}; return b[which]->at; }

int gpu_run(void *p, uint32_t pos) {
    Steps *g = p;
    if (pos >= g->s.cap) FAIL("too long");
    *(uint32_t *)g->p.at = pos;
    OK(ResetFences(dev, 1, &g->fence));
    VkSubmitInfo si = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .commandBufferCount = 1, .pCommandBuffers = &g->cmd};
    pthread_mutex_lock(&lock);
    VkResult r = QueueSubmit(queue, 1, &si, g->fence);
    pthread_mutex_unlock(&lock);
    if (r != VK_SUCCESS) FAIL("QueueSubmit: %d", r);
    OK(WaitForFences(dev, 1, &g->fence, 1, 20000000000ull));
    return 1;
}
