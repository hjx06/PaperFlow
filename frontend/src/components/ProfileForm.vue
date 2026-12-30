<script setup lang="ts">
import { ref, onUnmounted } from "vue";
import { ElMessage } from "element-plus";
import { useAuth } from "@/stores/auth";
import { request, upload } from "@/api/http";
import { dateTime, type Person } from "@/types/account";
import UserAvatar from "./common/UserAvatar.vue";
import ConfirmDialog from "./common/ConfirmDialog.vue";
const auth = useAuth();
const nickname = ref(auth.user?.nickname || ""),
  bio = ref(auth.user?.bio || ""),
  busy = ref(false),
  file = ref<File>(),
  preview = ref(""),
  progress = ref(0),
  confirm = ref(false);
function cancel() {
  if (preview.value) URL.revokeObjectURL(preview.value);
  preview.value = "";
  file.value = undefined;
  progress.value = 0;
}
onUnmounted(cancel);
function choose(e: Event) {
  const input = e.target as HTMLInputElement;
  const next = input.files?.[0];
  input.value = "";
  if (!next) return;
  cancel();
  if (
    next.size > 3 * 1024 * 1024 ||
    !["image/png", "image/jpeg", "image/webp"].includes(next.type)
  ) {
    ElMessage.error("请选择不超过 3 MB 的 JPG、PNG 或 WebP 图片");
    return;
  }
  file.value = next;
  preview.value = URL.createObjectURL(next);
}
async function save(action: "profile" | "upload" | "delete") {
  if (busy.value) return;
  busy.value = true;
  try {
    if (action === "profile") await auth.profile(nickname.value, bio.value);
    else {
      const url = "/users/me/avatar";
      if (action === "upload" && file.value) {
        const data = new FormData();
        data.append("file", file.value);
        auth.user = await upload<Person>(url, data, undefined, (n) => (progress.value = n));
      } else if (action === "delete") auth.user = await request<Person>({ url, method: "DELETE" });
      cancel();
    }
    ElMessage.success(action === "profile" ? "资料已保存" : "头像已更新");
  } catch (e) {
    ElMessage.error((e as Error).message);
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <div v-if="auth.user" class="stack profile">
    <div class="row photo">
      <img
        v-if="preview"
        :src="preview"
        alt="预览"
        class="avatar"
        @error="
          cancel();
          ElMessage.error('无法预览，请选择有效图片');
        "
      />
      <UserAvatar v-else :user="auth.user" />
      <div>
        <div class="row">
          <input
            id="picture"
            class="sr-only"
            type="file"
            accept="image/jpeg,image/png,image/webp"
            :disabled="busy"
            @change="choose"
          />
          <label for="picture" class="secondary cursor-pointer">
            {{ auth.user.avatar ? "更换头像" : "上传头像" }}
          </label>
          <button v-if="file" class="link" :disabled="busy" @click="save('upload')">
            确认上传
          </button>
          <button v-if="file" :disabled="busy" @click="cancel">取消</button>
          <button
            v-else-if="auth.user.avatar"
            class="failed"
            :disabled="busy"
            @click="confirm = true"
          >
            删除头像
          </button>
        </div>
        <small>JPG、PNG 或 WebP，最大 3 MB</small>
        <progress v-if="file && busy" :value="progress" max="100" />
      </div>
    </div>
    <dl class="details">
      <div>
        <dt>用户名</dt>
        <dd>{{ auth.user.username }}</dd>
      </div>
      <div>
        <dt>邮箱</dt>
        <dd>{{ auth.user.email }}</dd>
      </div>
      <div>
        <dt>角色</dt>
        <dd>{{ auth.admin ? "管理员" : "普通用户" }}</dd>
      </div>
      <div>
        <dt>注册时间</dt>
        <dd>{{ dateTime(auth.user.created_at) }}</dd>
      </div>
      <div>
        <dt>最近登录</dt>
        <dd>{{ dateTime(auth.user.last_login_at) }}</dd>
      </div>
    </dl>
    <form class="stack" @submit.prevent="save('profile')">
      <label>
        昵称
        <input v-model="nickname" maxlength="64" :placeholder="auth.user.username" />
      </label>
      <label>
        个人简介
        <textarea v-model="bio" maxlength="300" rows="3" placeholder="研究方向、兴趣或个人介绍" />
      </label>
      <button class="primary" :disabled="busy">保存资料</button>
    </form>
    <ConfirmDialog v-model="confirm" title="删除头像" @confirm="save('delete')">
      删除后将显示默认头像，确认继续吗？
    </ConfirmDialog>
  </div>
</template>
