<script setup lang="ts">
import {
  UserRound,
  LockKeyhole,
  Palette,
  SlidersHorizontal,
  Activity,
  Sun,
  Moon,
  Monitor,
} from "lucide-vue-next";
import { computed } from "vue";
import { useRoute } from "vue-router";
import { useAuth } from "@/stores/auth";
import SystemStatus from "@/components/SystemStatus.vue";
import ProfileForm from "@/components/ProfileForm.vue";
import SecurityForm from "@/components/SecurityForm.vue";
const auth = useAuth(),
  route = useRoute();
const tabs = [
  ["profile", "个人资料", UserRound],
  ["security", "账号安全", LockKeyhole],
  ["appearance", "外观设置", Palette],
  ["preferences", "使用偏好", SlidersHorizontal],
  ["system", "系统状态", Activity],
] as const;
const tab = computed(() => tabs.find((item) => item[0] === route.query.tab) || tabs[0]);
const themes = [
  ["light", "浅色", Sun],
  ["dark", "深色", Moon],
  ["system", "跟随系统", Monitor],
] as const;
</script>
<template>
  <div class="preferences">
    <div class="categories">
      <RouterLink
        v-for="[key, label, icon] in tabs"
        :key="key"
        :class="{ selected: tab[0] === key }"
        :to="{ path: '/settings', query: { tab: key } }"
      >
        <component :is="icon" />
        {{ label }}
      </RouterLink>
    </div>
    <section class="min-w-0">
      <SystemStatus v-if="tab[0] === 'system'" />
      <template v-else>
        <h1>{{ tab[1] }}</h1>
        <ProfileForm v-if="tab[0] === 'profile' && auth.user" :key="auth.user.id" />
        <SecurityForm v-else-if="tab[0] === 'security'" />
        <div v-else-if="tab[0] === 'appearance'">
          <p>主题随账号保存，登录后自动应用。</p>
          <div class="themes">
            <button
              v-for="[key, name, icon] in themes"
              :key="key"
              :aria-pressed="auth.options?.theme === key"
              :disabled="auth.saving"
              @click="auth.save({ theme: key })"
            >
              <component :is="icon" />
              {{ name }}
            </button>
          </div>
        </div>
        <label v-else class="row">
          <input
            type="checkbox"
            :checked="auth.options?.compact"
            :disabled="auth.saving"
            @change="auth.save({ compact: !auth.options?.compact })"
          />
          进入工作区时默认折叠侧边栏
        </label>
      </template>
    </section>
  </div>
</template>
