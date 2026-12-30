<script setup lang="ts">
import { Menu, LogOut, Settings, ShieldCheck, Palette, ChevronDown } from "lucide-vue-next";
import ThemeToggle from "@/components/common/ThemeToggle.vue";
import UserAvatar from "@/components/common/UserAvatar.vue";
import { useUi } from "@/stores/ui";
import { useAuth } from "@/stores/auth";
import { ref } from "vue";
import { useRouter } from "vue-router";
import { ElMessage } from "element-plus";
const ui = useUi(),
  auth = useAuth(),
  router = useRouter(),
  open = ref(false),
  busy = ref(false);
async function logout() {
  if (busy.value) return;
  busy.value = true;
  try {
    await auth.logout();
    await router.replace("/login");
    ElMessage.success("已退出登录");
  } catch (e) {
    ElMessage.error((e as Error).message);
  } finally {
    busy.value = false;
  }
}
function blur(event: FocusEvent) {
  if (!(event.currentTarget as HTMLElement).contains(event.relatedTarget as Node | null))
    open.value = false;
}
</script>
<template>
  <header class="bar">
    <button class="icon mobile" aria-label="打开导航" @click="ui.drawer = true"><Menu /></button>
    <strong class="mr-auto">{{ $route.meta.title }}</strong>
    <ThemeToggle />
    <div v-if="auth.user" class="accountMenu" @focusout="blur" @keydown.esc="open = false">
      <button class="row" :aria-expanded="open" aria-label="账号菜单" @click="open = !open">
        <UserAvatar :user="auth.user" />
        <ChevronDown />
      </button>
      <div v-if="open" class="popover panel" @click="open = false">
        <strong>{{ auth.user.nickname || auth.user.username }}</strong>
        <p>{{ auth.user.email }}</p>
        <hr />
        <RouterLink to="/settings">
          <Settings />
          个人资料
        </RouterLink>
        <RouterLink to="/settings?tab=appearance">
          <Palette />
          外观设置
        </RouterLink>
        <RouterLink v-if="auth.admin" to="/admin">
          <ShieldCheck />
          管理后台
        </RouterLink>
        <button :disabled="busy" @click="logout">
          <LogOut />
          退出登录
        </button>
      </div>
    </div>
  </header>
</template>
