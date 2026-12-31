import { createRouter, createWebHistory } from "vue-router";
import {
  LayoutDashboard,
  Library,
  Search,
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
import { ElMessage } from "element-plus";
import AppLayout from "@/layouts/AppLayout.vue";
import Placeholder from "@/views/Placeholder.vue";
export const pages = [
  ["dashboard", "科研工作台", LayoutDashboard],
  ["library", "文献库", Library],
  ["retrieval", "全文检索", Search],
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

import type { Component } from "vue";
const views: Record<string, () => Promise<{ default: Component }>> = {
  "mindmap/:id": () => import("@/views/ReviewPage.vue"),
  notes: () => import("@/views/NotesPage.vue"),
  reviews: () => import("@/views/WritingPage.vue"),
  comparison: () => import("@/views/ComparisonPage.vue"),
  chat: () => import("@/views/ChatPage.vue"),
  retrieval: () => import("@/views/RetrievalPage.vue"),
  library: () => import("@/views/LibraryPage.vue"),
  favorites: () => import("@/views/LibraryPage.vue"),
  trash: () => import("@/views/LibraryPage.vue"),
  dashboard: () => import("@/views/DashboardPage.vue"),
  settings: () => import("@/views/SettingsPage.vue"),
  admin: () => import("@/views/AdminPage.vue"),
};
import { useAuth } from "@/stores/auth";
const router = createRouter({
  history: createWebHistory(),
  scrollBehavior(to, from, saved) {
    if (saved) {
      // 文献列表需要等待服务端分页结果再恢复滚动位置。
      if (from.name === "reader" && saved.top > 0) {
        const position = saved;
        return new Promise<typeof saved>((resolve) => {
          const check = () => {
            if (document.documentElement.scrollHeight >= innerHeight + saved.top - 1) finish();
          };
          const observer = new ResizeObserver(check);
          const timeout = setTimeout(finish, 3000);
          function finish() {
            observer.disconnect();
            clearTimeout(timeout);
            resolve(position);
          }
          observer.observe(document.body);
        });
      }
      return saved;
    }
    if (from.name === "reader") return false;
    return to.hash ? { el: to.hash } : { top: 0 };
  },
  routes: [
    {
      name: "reader",
      path: "/reader/:id",
      meta: { private: true, title: "文献阅读" },
      component: () => import("@/views/ReaderPage.vue"),
    },
    { path: "/", component: () => import("@/views/HomePage.vue"), meta: { title: "研析智库" } },
    ...["login", "register"].map((path) => ({
      path: "/" + path,
      component: () => import("@/views/AuthPage.vue"),
      meta: { title: path === "login" ? "登录" : "注册" },
    })),
    { path: "/404", component: Placeholder, meta: { title: "页面不存在", icon: FileQuestion } },
    {
      path: "/403",
      component: () => import("@/views/ForbiddenPage.vue"),
      meta: { title: "权限不足" },
    },
    {
      path: "/",
      component: AppLayout,
      meta: { private: true },
      children: [
        {
          path: "comparison/:id",
          meta: { title: "文献对比", icon: Columns3 },
          component: views.comparison,
        },
        {
          path: "review/:id?",
          meta: { title: "论文精读", icon: BookOpenText },
          component: () => import("@/views/ReviewPage.vue"),
        },
        {
          path: "mindmap",
          meta: { title: "思维导图", icon: Network },
          component: () => import("@/views/ReviewPage.vue"),
        },
        ...pages
          .slice(0, 13)
          .filter(([path]) => path !== "reader/:id")
          .map(([path, title, icon]) => ({
            path,
            meta: { title, icon, admin: path === "admin" },
            component: views[path] || Placeholder,
          })),
        {
          path: "admin/users",
          component: () => import("@/views/AdminUsers.vue"),
          meta: { admin: true, title: "用户管理" },
        },
      ],
    },
    { path: "/:pathMatch(.*)*", redirect: "/404" },
  ],
});
// 首次导航先恢复 Cookie 对应的账号，避免登录页闪现。服务端仍独立检查每次请求。
router.beforeEach(async (to, from) => {
  const auth = useAuth();
  if (!auth.ready) await auth.refresh();
  if (to.meta.private && !auth.user) return { path: "/login", query: { redirect: to.fullPath } };
  if (to.path !== from.path && to.meta.private && from.meta.private && auth.user) {
    try {
      await auth.load();
    } catch (e) {
      if (auth.user) ElMessage.error((e as Error).message);
      return false;
    }
  }
  if (to.meta.admin && !auth.admin) return "/403";
  if (auth.user && ["/login", "/register"].includes(to.path)) return "/dashboard";
});
router.afterEach((to) => {
  document.title = String(to.meta.title) + " · PaperFlow";
});
export default router;
