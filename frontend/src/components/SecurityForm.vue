<script setup lang="ts">
import { ref } from "vue";
import { useRouter } from "vue-router";
import { ElMessage } from "element-plus";
import PasswordInput from "./common/PasswordInput.vue";
import ConfirmDialog from "./common/ConfirmDialog.vue";
import { strong } from "@/utils/password";
import { useAuth } from "@/stores/auth";
const auth = useAuth(),
  router = useRouter();
const old = ref(""),
  next = ref(""),
  repeat = ref(""),
  open = ref(false),
  busy = ref(false);
async function change() {
  if (busy.value) return;
  busy.value = true;
  try {
    await auth.password(old.value, next.value);
    ElMessage.success("密码已修改，请重新登录");
    await router.replace("/login");
  } catch (e) {
    ElMessage.error((e as Error).message);
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <form class="stack security" @submit.prevent="open = true">
    <PasswordInput v-model="old" current label="当前密码" />
    <div>
      <PasswordInput v-model="next" label="新密码" />
      <small>8–128 位，包含字母和数字</small>
    </div>
    <PasswordInput v-model="repeat" label="确认新密码" />
    <small v-if="repeat && next !== repeat" class="failed">两次密码不一致</small>
    <button class="primary" :disabled="busy || !strong(next) || next !== repeat || !old">
      修改密码
    </button>
    <ConfirmDialog v-model="open" title="确认修改密码" @confirm="change">
      所有设备将退出登录，请使用新密码重新登录。
    </ConfirmDialog>
  </form>
</template>
