// Refuses a TCP port that belongs to a server to every other program, with the error it would get if the server were up.
// A program is recognised by the systemd unit it runs in, at any depth. Anything unreadable or unknown is let through:
// a guard that fails must not take the servers down with it.
#include <linux/bpf.h>
#include <linux/errno.h>
#include <bpf/bpf_helpers.h>
#include <bpf/bpf_endian.h>
#include <bpf/bpf_core_read.h>

#define UNIT 120
#define DEPTH 12
#define STREAM 1

struct kernfs_node {
	const char *name;
} __attribute__((preserve_access_index));

struct cgroup {
	int level;
	struct kernfs_node *kn;
	struct cgroup *ancestors[0];
} __attribute__((preserve_access_index));

struct css_set {
	struct cgroup *dfl_cgrp;
} __attribute__((preserve_access_index));

struct task_struct {
	struct css_set *cgroups;
} __attribute__((preserve_access_index));

struct claim {
	__u32 port;
	char unit[UNIT];
};

struct attempt {
	__u32 port;
	char unit[UNIT];
	char program[16];
};

// The ports that belong to someone, and who may have each of them.
struct {
	__uint(type, BPF_MAP_TYPE_HASH);
	__uint(max_entries, 4096);
	__type(key, __u32);
	__type(value, __u32);
} guarded SEC(".maps");

struct {
	__uint(type, BPF_MAP_TYPE_HASH);
	__uint(max_entries, 16384);
	__type(key, struct claim);
	__type(value, __u32);
} claims SEC(".maps");

struct {
	__uint(type, BPF_MAP_TYPE_LRU_HASH);
	__uint(max_entries, 256);
	__type(key, struct attempt);
	__type(value, __u32);
} refused SEC(".maps");

static __always_inline int judge(struct bpf_sock_addr *ctx)
{
	__u32 port = bpf_ntohs(ctx->user_port), one = 1;

	if (ctx->type != STREAM || !port || !bpf_map_lookup_elem(&guarded, &port))
		return 1;
	// Containers have ports of their own.
	if (bpf_get_netns_cookie(ctx) != bpf_get_netns_cookie(0))
		return 1;

	struct task_struct *task = (void *)bpf_get_current_task();
	struct cgroup *leaf = BPF_CORE_READ(task, cgroups, dfl_cgrp);
	int level = leaf ? BPF_CORE_READ(leaf, level) : -1;

	if (level < 0)
		return 1;

	struct attempt attempt = { .port = port };
	void *ancestors = (void *)leaf + bpf_core_field_offset(struct cgroup, ancestors);

	for (int depth = 0; depth < DEPTH && depth <= level; depth++) {
		struct claim claim = { .port = port };
		struct cgroup *group = 0;
		const char *name;

		if (bpf_probe_read_kernel(&group, sizeof(group), ancestors + depth * sizeof(group)) || !group)
			return 1;
		name = BPF_CORE_READ(group, kn, name);
		if (bpf_probe_read_kernel_str(claim.unit, sizeof(claim.unit), name) < 0)
			return 1;
		if (bpf_map_lookup_elem(&claims, &claim))
			return 1;
		if (depth == level)
			__builtin_memcpy(attempt.unit, claim.unit, sizeof(attempt.unit));
	}

	bpf_get_current_comm(attempt.program, sizeof(attempt.program));
	bpf_map_update_elem(&refused, &attempt, &one, BPF_ANY);
	bpf_set_retval(-EADDRINUSE);
	return 0;
}

SEC("cgroup/bind4")
int guard4(struct bpf_sock_addr *ctx)
{
	return judge(ctx);
}

SEC("cgroup/bind6")
int guard6(struct bpf_sock_addr *ctx)
{
	return judge(ctx);
}

char LICENSE[] SEC("license") = "GPL";
