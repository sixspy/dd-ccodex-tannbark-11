const ViewDashboard = {
  emits: ["msg"],
  data() {
    return { stats: {}, meta: null };
  },
  async mounted() {
    await this.reload();
  },
  methods: {
    async reload() {
      try {
        const [d, m] = await Promise.all([BarkApi.dashboard(), BarkApi.meta()]);
        this.stats = d.data || {};
        this.meta = m;
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
  },
  template: `
  <div>
    <div class="flow-chain">
      <span>生皮入池</span><span class="sep">→</span>
      <span>浸酸测值</span><span class="sep">→</span>
      <span>鞣液封存</span><span class="sep">→</span>
      <span>鞣制结批</span><span class="sep">→</span>
      <span>厚度检选</span><span class="sep">→</span>
      <span>色牢度报告</span><span class="sep">→</span>
      <span>正式等级签</span><span class="sep">→</span>
      <span>成革库位</span><span class="sep">→</span>
      <span>裁样发运</span>
    </div>
    <div class="panel" style="border-color:#c4a574">
      <h3>tannbark-11 色牢度贴签闸（甲路径 · 事务齐套闸）</h3>
      <p style="font-size:0.88rem;line-height:1.8;color:#e8dcc8;margin:0 0 12px">
        主链路：<strong style="color:#c4a574">色牢度报告未出禁贴正式等级签</strong>。
        报告齐套闸与正式等级签写入同一数据库事务，失败正式区不增行；
        等级签主键＝已出报告号，禁预贴；并发争用键
        <span class="tag wait">{{ stats.label_lock_key || '报告贴签锁' }}</span>
        双请求恰一成。
      </p>
      <div class="stat-grid">
        <div class="stat-card"><div class="num">{{ stats.fastness_reports_issued || 0 }}</div><div class="lbl">已出齐套报告</div></div>
        <div class="stat-card"><div class="num">{{ stats.official_grade_labels || 0 }}</div><div class="lbl">正式等级签</div></div>
        <div class="stat-card"><div class="num" :style="{color: (stats.reportless_closed_batches||0)>0 ? '#b85c4a' : '#5a8f6a'}">{{ stats.reportless_closed_batches || 0 }}</div><div class="lbl">无报告闭合批次(红面)</div></div>
        <div class="stat-card"><div class="num">{{ stats.fastness_reports_draft || 0 }}</div><div class="lbl">草稿报告</div></div>
      </div>
    </div>
    <div class="panel">
      <h3>台账概览</h3>
      <div class="stat-grid">
        <div class="stat-card"><div class="num">{{ stats.hide_lots || 0 }}</div><div class="lbl">生皮批次</div></div>
        <div class="stat-card"><div class="num">{{ stats.pools || 0 }}</div><div class="lbl">入池单</div></div>
        <div class="stat-card"><div class="num">{{ stats.sealed_recipes || 0 }}</div><div class="lbl">已封存配方</div></div>
        <div class="stat-card"><div class="num">{{ stats.formal_batches || 0 }}</div><div class="lbl">正式结批</div></div>
        <div class="stat-card"><div class="num">{{ stats.passed_gauge || 0 }}</div><div class="lbl">合格检厚</div></div>
        <div class="stat-card"><div class="num">{{ stats.cut_orders || 0 }}</div><div class="lbl">发运单</div></div>
      </div>
      <button class="btn" style="margin-top:12px" @click="reload">刷新</button>
    </div>
    <div class="panel" v-if="meta">
      <h3>系统元信息</h3>
      <p style="font-size:0.88rem;line-height:1.7;color:#e8dcc8">
        {{ meta.name }} · {{ meta.domain }} / {{ meta.subdomain }}<br/>
        端口 {{ meta.port }} · 不变量：{{ (meta.invariants||[]).join('；') }}
      </p>
    </div>
  </div>
  `,
};