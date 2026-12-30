import { createRouter, createWebHistory } from "vue-router";
import {
  LayoutDashboard,
  Library,
  MessagesSquare,
  Columns3,
  NotebookPen,
  BookOpenText,
  Star,
  Trash2,
  Settings,
  ShieldCheck,
  BookOpen,
  Network,
  LogIn,
  UserPlus,
  FileQuestion,
} from "lucide-vue-next";
import AppLayout from "@/layouts/AppLayout.vue";
import Placeholder from "@/views/Placeholder.vue";
export const pages = [
  ["dashboard", "科研工作台", LayoutDashboard],
  ["library", "文献库", Library],
  ["chat", "智能问答", MessagesSquare],
  ["comparison", "文献对比", Columns3],
  ["notes", "科研笔记", NotebookPen],
  ["reviews", "综述助手", BookOpenText],
  ["favorites", "我的收藏", Star],
  ["trash", "回收站", Trash2],
  ["settings", "个人设置", Settings],
  ["admin", "管理后台", ShieldCheck],
  ["reader/:id", "文献阅读", BookOpen],
  ["mindmap/:id", "思维导图", Network],
  ["login", "登录", LogIn],
  ["register", "注册", UserPlus],
  ["404", "页面不存在", FileQuestion],
] as const;
const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: "/",
      component: () => import("@/views/HomePage.vue"),
      meta: { title: "研析智库" },
    },
    {
      path: "/",
      component: AppLayout,
      children: pages.map(([path, title, icon]) => ({
        path,
        meta: { title, icon },
        component: path === "settings" ? () => import("@/views/SettingsPage.vue") : Placeholder,
      })),
    },
    { path: "/:pathMatch(.*)*", redirect: "/404" },
  ],
});
router.afterEach((to) => {
  document.title = String(to.meta.title) + " · PaperFlow";
});
export default router;
