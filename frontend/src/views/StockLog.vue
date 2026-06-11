<template>
  <div>
    <el-form :inline="true" class="mb-4">
      <el-form-item label="SKU">
        <el-select v-model="filter.sku_id" placeholder="全部" clearable filterable style="width: 160px">
          <el-option v-for="s in skuList" :key="s.id" :label="`${s.code} ${s.name}`" :value="s.id" />
        </el-select>
      </el-form-item>
      <el-form-item label="库位">
        <el-select v-model="filter.location_id" placeholder="全部" clearable filterable style="width: 160px">
          <el-option v-for="l in areaList" :key="l.id" :label="l.name" :value="l.id" />
        </el-select>
      </el-form-item>
      <el-form-item label="批次号">
        <el-input v-model="filter.batch_no" placeholder="模糊搜索" clearable style="width: 140px" />
      </el-form-item>
      <el-form-item label="业务类型">
        <el-select v-model="filter.biz_type" placeholder="全部" clearable style="width: 130px">
          <el-option v-for="t in bizTypes" :key="t.value" :label="t.label" :value="t.value" />
        </el-select>
      </el-form-item>
      <el-form-item label="操作人">
        <el-select v-model="filter.operator_id" placeholder="全部" clearable filterable style="width: 130px">
          <el-option v-for="u in userList" :key="u.id" :label="u.real_name || u.username" :value="u.id" />
        </el-select>
      </el-form-item>
      <el-form-item label="业务单号">
        <el-input v-model="filter.biz_no" placeholder="模糊搜索" clearable style="width: 150px" />
      </el-form-item>
      <el-form-item label="时间区间">
        <el-date-picker
          v-model="timeRange"
          type="datetimerange"
          range-separator="~"
          start-placeholder="开始"
          end-placeholder="结束"
          value-format="YYYY-MM-DDTHH:mm:ss"
          style="width: 340px"
        />
      </el-form-item>
      <el-form-item>
        <el-button type="primary" @click="resetAndLoad" :icon="Search">查询</el-button>
        <el-button @click="resetFilter" :icon="RefreshLeft">重置</el-button>
      </el-form-item>
    </el-form>

    <el-table :data="logs" border v-loading="loading" row-key="id" :row-class-name="rowClassName">
      <el-table-column prop="id" label="ID" width="70" />
      <el-table-column prop="created_at" label="时间" width="170">
        <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
      </el-table-column>
      <el-table-column label="SKU" min-width="140">
        <template #default="{ row }">{{ row.sku ? `${row.sku.code} ${row.sku.name}` : '-' }}</template>
      </el-table-column>
      <el-table-column label="库位" min-width="110">
        <template #default="{ row }">{{ row.location ? row.location.name : '-' }}</template>
      </el-table-column>
      <el-table-column prop="batch_no" label="批次" width="120" />
      <el-table-column label="业务类型" width="100">
        <template #default="{ row }">
          <el-tag :type="bizTypeTag(row.biz_type)" size="small">{{ bizTypeLabel(row.biz_type) }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="biz_no" label="业务单号" min-width="150">
        <template #default="{ row }">
          <span class="biz-no">{{ row.biz_no || '-' }}</span>
        </template>
      </el-table-column>
      <el-table-column label="变动数量" width="100" align="right">
        <template #default="{ row }">
          <span :style="{ color: row.change_qty > 0 ? '#67c23a' : '#f56c6c', fontWeight: 600 }">
            {{ row.change_qty > 0 ? `+${row.change_qty}` : row.change_qty }}
          </span>
        </template>
      </el-table-column>
      <el-table-column prop="before_qty" label="变动前" width="90" align="right" />
      <el-table-column prop="after_qty" label="变动后" width="90" align="right" />
      <el-table-column label="操作人" width="90">
        <template #default="{ row }">{{ row.operator ? (row.operator.real_name || row.operator.username) : '-' }}</template>
      </el-table-column>
    </el-table>

    <div class="pagination-bar">
      <el-button :disabled="!hasPrev" @click="prevPage" :icon="ArrowLeft">上一页</el-button>
      <span class="page-info">按时间倒序 · 复合游标分页</span>
      <el-button :disabled="!hasNext" @click="nextPage">
        下一页<el-icon class="el-icon--right"><ArrowRight /></el-icon>
      </el-button>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, computed } from 'vue'
import { Search, RefreshLeft, ArrowLeft, ArrowRight } from '@element-plus/icons-vue'
import request from '../api/request.js'

const loading = ref(false)
const logs = ref([])
const skuList = ref([])
const areaList = ref([])
const userList = ref([])
const timeRange = ref(null)

const pageInfo = ref({
  has_more: false,
  next_cursor_id: null,
  next_cursor_time: null,
})

const prevCursors = ref([])

const hasPrev = computed(() => prevCursors.value.length > 0)
const hasNext = computed(() => pageInfo.value.has_more)

const filter = ref({
  sku_id: '',
  location_id: '',
  batch_no: '',
  biz_type: '',
  operator_id: '',
  biz_no: '',
})

const bizTypes = [
  { value: 'inbound', label: '入库' },
  { value: 'outbound', label: '出库' },
  { value: 'move_out', label: '移出' },
  { value: 'move_in', label: '移入' },
  { value: 'adjustment', label: '盘点调整' },
]

function bizTypeLabel(t) {
  const map = { inbound: '入库', outbound: '出库', move_out: '移出', move_in: '移入', adjustment: '盘点调整' }
  return map[t] || t || '-'
}

function bizTypeTag(t) {
  const map = { inbound: 'success', outbound: 'danger', move_out: 'warning', move_in: 'warning', adjustment: 'info' }
  return map[t] || ''
}

function formatDateTime(d) {
  if (!d) return '-'
  const dt = new Date(d)
  const pad = (n) => String(n).padStart(2, '0')
  return `${dt.getFullYear()}-${pad(dt.getMonth() + 1)}-${pad(dt.getDate())} ${pad(dt.getHours())}:${pad(dt.getMinutes())}:${pad(dt.getSeconds())}`
}

function rowClassName({ row }) {
  if (row.biz_type === 'move_out' || row.biz_type === 'move_in') return 'row-move'
  return ''
}

function buildBaseParams() {
  const p = { limit: 20 }
  if (filter.value.sku_id) p.sku_id = filter.value.sku_id
  if (filter.value.location_id) p.location_id = filter.value.location_id
  if (filter.value.batch_no) p.batch_no = filter.value.batch_no
  if (filter.value.biz_type) p.biz_type = filter.value.biz_type
  if (filter.value.operator_id) p.operator_id = filter.value.operator_id
  if (filter.value.biz_no) p.biz_no = filter.value.biz_no
  if (timeRange.value && timeRange.value.length === 2) {
    p.start_time = timeRange.value[0]
    p.end_time = timeRange.value[1]
  }
  return p
}

async function fetchPage(cursorId, cursorTime, direction) {
  loading.value = true
  try {
    const params = buildBaseParams()
    if (cursorId != null && cursorTime != null) {
      params.cursor_id = cursorId
      params.cursor_time = cursorTime
      params.scan_dir = direction
    }
    const res = await request.get('/inventory/logs', { params })
    logs.value = res.items
    pageInfo.value = {
      has_more: res.has_more,
      next_cursor_id: res.next_cursor_id,
      next_cursor_time: res.next_cursor_time,
    }
  } finally {
    loading.value = false
  }
}

function resetAndLoad() {
  prevCursors.value = []
  fetchPage(null, null, 'older')
}

async function nextPage() {
  if (!hasNext.value) return
  const firstItem = logs.value[0]
  if (firstItem) {
    prevCursors.value.push({ id: firstItem.id, time: firstItem.created_at })
  }
  await fetchPage(pageInfo.value.next_cursor_id, pageInfo.value.next_cursor_time, 'older')
}

async function prevPage() {
  if (!hasPrev.value) return
  const cursor = prevCursors.value.pop()
  await fetchPage(cursor.id, cursor.time, 'newer')
}

function resetFilter() {
  filter.value = { sku_id: '', location_id: '', batch_no: '', biz_type: '', operator_id: '', biz_no: '' }
  timeRange.value = null
  resetAndLoad()
}

onMounted(async () => {
  const [skus, areas, operators] = await Promise.all([
    request.get('/skus?limit=1000'),
    request.get('/warehouse/areas'),
    request.get('/inventory/log-operators'),
  ])
  skuList.value = skus
  areaList.value = areas
  userList.value = operators
  resetAndLoad()
})
</script>

<style scoped>
.pagination-bar {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 16px;
  margin-top: 16px;
}
.page-info {
  font-size: 13px;
  color: #909399;
}
.biz-no {
  font-family: 'Courier New', Courier, monospace;
  font-weight: 600;
  color: #409eff;
}
:deep(.row-move) {
  background-color: #fdf6ec !important;
}
</style>
