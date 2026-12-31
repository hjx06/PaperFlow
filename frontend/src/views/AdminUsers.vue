<script setup lang="ts">
import { useRouter, useRoute } from "vue-router";
import { ref, watch, onUnmounted } from "vue";
import { ElMessage, ElDialog } from "element-plus";
import "element-plus/es/components/dialog/style/css";
import { request } from "@/api/http";
import type { Person, Page } from "@/types/account";
import { dateTime } from "@/types/account";
import UserAvatar from "@/components/common/UserAvatar.vue";
import ConfirmDialog from "@/components/common/ConfirmDialog.vue";
import { useAuth } from "@/stores/auth";
const router = useRouter(),
  route = useRoute();
const auth = useAuth();
const q = ref(""),
  role = ref(""),
  active = ref(""),
  page = ref(1),
  size = 10;
const rows = ref<Page>(),
  error = ref(""),
  busy = ref(false),
  working = ref(false),
  detail = ref<Person>(),
  target = ref<Person>(),
  confirm = ref(false),
  show = ref(false);
let controller: AbortController | undefined;
async function load(n = 1, sync = true) {
  if (sync) {
    const query = {
      page: String(n),
      active: active.value || undefined,
      role: role.value || undefined,
      q: q.value || undefined,
    };
    if (
      n !== Number(route.query.page || 1) ||
      [q.value, active.value, role.value].some(
        (v, i) => v !== (route.query[["q", "active", "role"][i]] || ""),
      )
    ) {
      await router.push({ query });
      return;
    }
  }
  controller?.abort();
  controller = new AbortController();
  const { signal } = controller;
  busy.value = true;
  error.value = "";
  page.value = n;
  rows.value = undefined;
  try {
    const result = await request<Page>({
      url: "/admin/users",
      params: {
        q: q.value,
        role: role.value || undefined,
        active: active.value || undefined,
        page: n,
        size,
      },
      signal,
    });
    if (!signal.aborted) {
      if (!result.items.length && n > 1) {
        await load(n - 1);
        return;
      }
      rows.value = result;
    }
  } catch (e) {
    if (!signal.aborted) error.value = (e as Error).message;
  } finally {
    if (!signal.aborted) busy.value = false;
  }
}
async function inspect(id: number) {
  working.value = true;
  try {
    detail.value = await request<Person>({ url: "/admin/users/" + id });
    show.value = true;
  } catch (e) {
    ElMessage.error((e as Error).message);
  } finally {
    working.value = false;
  }
}
async function toggle() {
  if (!target.value || working.value) return;
  working.value = true;
  try {
    await request({
      url: "/admin/users/" + target.value.id + "/status",
      method: "PATCH",
      data: { is_active: !target.value.is_active },
    });
    ElMessage.success("账号状态已更新");
    await load(page.value);
  } catch (e) {
    ElMessage.error((e as Error).message);
  } finally {
    working.value = false;
  }
}
watch(
  () => route.fullPath,
  () => {
    active.value = String(route.query.active || "");
    q.value = String(route.query.q || "");
    role.value = String(route.query.role || "");
    void load(Number(route.query.page) || 1, false);
  },
  { immediate: true },
);
onUnmounted(() => controller?.abort());
</script>
<template>
  <div class="row justify-between">
    <h1>用户管理</h1>
    <RouterLink to="/admin" class="link">返回概览</RouterLink>
  </div>
  <form class="filters" @submit.prevent="load()">
    <input
      v-model.trim="q"
      type="search"
      maxlength="254"
      placeholder="搜索用户名或邮箱"
      aria-label="搜索用户"
    />
    <select v-model="role" aria-label="角色" @change="load()">
      <option value="">全部角色</option>
      <option value="user">普通用户</option>
      <option value="admin">管理员</option>
    </select>
    <select v-model="active" aria-label="状态" @change="load()">
      <option value="">全部状态</option>
      <option value="true">正常</option>
      <option value="false">已禁用</option>
    </select>
    <button class="primary" :disabled="busy">搜索</button>
  </form>
  <p v-if="busy">正在读取用户…</p>
  <p v-else-if="error" role="alert" class="failed">
    {{ error }}
    <button @click="load()">重试</button>
  </p>
  <template v-else-if="rows">
    <section class="panel tableWrap">
      <table v-if="rows.total">
        <thead>
          <tr>
            <th>用户 / ID</th>
            <th>昵称</th>
            <th>邮箱</th>
            <th>角色</th>
            <th>状态</th>
            <th>注册时间</th>
            <th>最后登录</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="u in rows.items" :key="u.id">
            <td>
              <div class="row">
                <UserAvatar :user="u" />
                <div>
                  {{ u.username }}
                  <p>#{{ u.id }}</p>
                </div>
              </div>
            </td>
            <td>{{ u.nickname || "—" }}</td>
            <td>{{ u.email }}</td>
            <td>{{ u.role === "admin" ? "管理员" : "普通用户" }}</td>
            <td :class="u.is_active ? 'ok' : 'failed'">{{ u.is_active ? "正常" : "已禁用" }}</td>
            <td>{{ dateTime(u.created_at) }}</td>
            <td>{{ dateTime(u.last_login_at) }}</td>
            <td>
              <div class="row">
                <button class="link" :disabled="working" @click="inspect(u.id)">详情</button>
                <button
                  v-if="auth.user?.id !== u.id"
                  :class="u.is_active ? 'failed' : 'ok'"
                  :disabled="working"
                  @click="
                    target = u;
                    confirm = true;
                  "
                >
                  {{ u.is_active ? "禁用" : "启用" }}
                </button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
      <p v-else class="p-8 text-center">没有找到符合条件的用户</p>
    </section>
    <div class="row mt-5 justify-end">
      <small>共 {{ rows.total }} 人 · 第 {{ page }} 页</small>
      <button class="secondary" :disabled="page === 1" @click="load(page - 1)">上一页</button>
      <button class="secondary" :disabled="page * size >= rows.total" @click="load(page + 1)">
        下一页
      </button>
    </div>
  </template>
  <ElDialog v-model="show" title="用户详情" width="min(460px,92vw)">
    <div v-if="detail" class="stack">
      <UserAvatar :user="detail" />
      <strong>{{ detail.nickname || detail.username }} · #{{ detail.id }}</strong>
      <p>{{ detail.username }} · {{ detail.email }}</p>
      <p>{{ detail.bio || "暂无个人简介" }}</p>
      <p>
        {{ detail.role === "admin" ? "管理员" : "普通用户" }} ·
        {{ detail.is_active ? "正常" : "已禁用" }}
      </p>
      <p>
        注册于 {{ dateTime(detail.created_at) }}
        <br />
        最近登录 {{ dateTime(detail.last_login_at) }}
      </p>
    </div>
  </ElDialog>
  <ConfirmDialog
    v-model="confirm"
    :title="target?.is_active ? '禁用账号' : '启用账号'"
    @confirm="toggle"
  >
    确认{{ target?.is_active ? "禁用" : "启用" }} {{ target?.username }} 吗？{{
      target?.is_active ? "该用户的全部会话将立即失效。" : ""
    }}
  </ConfirmDialog>
</template>
