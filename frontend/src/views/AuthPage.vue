<script setup lang="ts">
import { computed, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { useAuth } from "@/stores/auth";
import { ElMessage } from "element-plus";
import PasswordInput from "@/components/common/PasswordInput.vue";
import BrandLink from "@/components/common/BrandLink.vue";
import ThemeToggle from "@/components/common/ThemeToggle.vue";
import { ArrowRight } from "lucide-vue-next";
import { strong } from "@/utils/password";
const route = useRoute(),
  router = useRouter(),
  auth = useAuth();
const signup = route.path === "/register",
  account = ref(""),
  email = ref(""),
  password = ref(""),
  confirm = ref(""),
  remember = ref(false),
  busy = ref(false),
  error = ref(route.query.expired ? "登录已失效，请重新登录" : "");
const invalidName = computed(() => signup && !/^[A-Za-z][A-Za-z0-9_]{2,31}$/.test(account.value));
const invalidEmail = computed(() => signup && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.value));
const strength = computed(() =>
  !strong(password.value)
    ? "弱"
    : password.value.length >= 12 && /[^a-z0-9]/i.test(password.value)
      ? "强"
      : "中",
);
const redirect = computed(() => {
  const path = route.query.redirect;
  // 只允许本应用中已注册的工作区路由，拒绝协议相对地址和反斜杠。
  return typeof path === "string" &&
    /^\/(?![\/\\])/.test(path) &&
    !path.includes("\\") &&
    router.resolve(path).meta.private
    ? path
    : "/dashboard";
});
async function submit() {
  if (busy.value) return;
  if (
    !account.value ||
    invalidName.value ||
    invalidEmail.value ||
    (signup && (!strong(password.value) || password.value !== confirm.value))
  ) {
    error.value = "请检查表单内容";
    return;
  }
  busy.value = true;
  error.value = "";
  try {
    if (signup) {
      await auth.register(account.value, email.value, password.value);
      ElMessage.success("注册成功，请登录");
      await router.replace({ path: "/login", query: { redirect: route.query.redirect } });
    } else {
      await auth.login(account.value, password.value, remember.value);
      await router.replace(redirect.value);
    }
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <main class="authPage">
    <header>
      <BrandLink />
      <ThemeToggle />
    </header>
    <section class="authStory">
      <div class="eyebrow">研析智库 &nbsp; / &nbsp; PAPERFLOW</div>
      <h2>
        从一篇论文，
        <br />
        到一条清晰的研究脉络。
      </h2>
      <img src="/folio.svg" alt="" />
    </section>
    <section class="authBody">
      <form class="stack" @submit.prevent="submit">
        <div>
          <h1>{{ signup ? "创建账号" : "欢迎回来" }}</h1>
          <p>
            {{
              signup ? "注册 PaperFlow，开启你的科研工作区。" : "登录你的 PaperFlow 科研工作区。"
            }}
          </p>
        </div>
        <label>
          {{ signup ? "用户名" : "用户名或邮箱" }}
          <input
            v-model.trim="account"
            autocomplete="username"
            :maxlength="signup ? 32 : 254"
            required
            :placeholder="signup ? '3–32 位，以字母开头' : '请输入用户名或邮箱'"
          />
          <small v-if="account && invalidName" class="failed">
            请以字母开头，使用 3–32 位字母、数字或下划线
          </small>
        </label>
        <label v-if="signup">
          邮箱
          <input
            v-model.trim="email"
            type="email"
            autocomplete="email"
            maxlength="254"
            placeholder="name@example.com"
            required
          />
          <small v-if="email && invalidEmail" class="failed">请输入有效邮箱</small>
        </label>
        <div>
          <PasswordInput v-model="password" label="密码" :current="!signup" />
          <small v-if="signup" :class="{ failed: password && strength === '弱' }">
            8–128 位，包含字母和数字 {{ password ? "· 强度" + strength : "" }}
          </small>
        </div>
        <div v-if="signup">
          <PasswordInput v-model="confirm" label="确认密码" />
          <small v-if="confirm && password !== confirm" class="failed">两次密码不一致</small>
        </div>
        <label v-else class="row">
          <input v-model="remember" type="checkbox" />
          记住登录状态 30 天
        </label>
        <p v-if="error" role="alert" class="failed">{{ error }}</p>
        <button class="primary" :disabled="busy">
          {{ busy ? "请稍候…" : signup ? "注册" : "登录" }}
          <ArrowRight />
        </button>
        <p class="text-center">
          {{ signup ? "已有账号？" : "还没有账号？" }}
          <RouterLink
            class="link"
            :to="{
              path: signup ? '/login' : '/register',
              query: { redirect: route.query.redirect },
            }"
          >
            {{ signup ? "去登录" : "立即注册" }}
          </RouterLink>
        </p>
      </form>
    </section>
  </main>
</template>
