<script setup lang="ts">
import { RefreshCw, Server, Database, Tag, Terminal } from "lucide-vue-next";
import { ElButton } from "element-plus";
import "element-plus/es/components/button/style/css";
import StatusBadge from "@/components/common/StatusBadge.vue";
import PageHeader from "@/components/common/PageHeader.vue";
import ErrorState from "@/components/common/ErrorState.vue";
import { useStatus } from "@/composables/useStatus";
const { backend, db, info, busy, error, refresh } = useStatus();
import AiReport from "@/components/AiReport.vue";
</script>
<template>
  <PageHeader title="系统状态">
    <ElButton class="secondary" :disabled="busy" @click="refresh">
      <RefreshCw :class="{ 'animate-spin': busy }" />
      {{ busy ? "检测中" : "重新检测" }}
    </ElButton>
  </PageHeader>
  <section class="panel checks">
    <div>
      <Server />
      后端服务
      <StatusBadge :state="backend" />
    </div>
    <div>
      <Database />
      数据库
      <StatusBadge :state="db" />
    </div>
    <div>
      <Tag />
      系统版本
      <span>{{ info?.version ?? "—" }}</span>
    </div>
    <div>
      <Terminal />
      运行环境
      <span>{{ info?.environment ?? "—" }}</span>
    </div>
    <ErrorState v-if="error">{{ error }}</ErrorState>
  </section>
  <AiReport />
</template>
