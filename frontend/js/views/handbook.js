const ViewHandbook = {
  emits: ["msg"],
  data() {
    return { steps: [], tannins: [], glossary: [], f11: null };
  },
  async mounted() {
    try {
      const r = await BarkApi.handbook();
      this.steps = (r.data && r.data.steps) || [];
      this.tannins = (r.data && r.data.tannins) || [];
      this.glossary = r.glossary || [];
      this.f11 = (r.data && r.data.tb_f11) || null;
    } catch (e) {
      this.$emit("msg", e.message);
    }
  },
  template: `
  <div>
    <div class="panel" v-if="f11" style="border-color:#c4a574">
      <h3>鞣槽交接簿 · {{ f11.ticket }} 专抄：{{ f11.title }}</h3>
      <p style="font-size:0.9rem;line-height:1.8;color:#e8dcc8;margin:0 0 8px">
        <span class="tag bad">事故抄录</span>
        <strong style="color:#b85c4a">「{{ f11.incident }}」</strong>
      </p>
      <p style="font-size:0.88rem;line-height:1.8;color:#e8dcc8;margin:0 0 8px">
        主链路：<strong style="color:#c4a574">{{ f11.main_chain }}</strong>；
        争用键：<span class="tag wait">{{ f11.lock_key }}</span>；
        落库口径择路：<span class="tag ok">{{ f11.chosen_path }}（{{ f11.rule }}）</span>
      </p>
      <p style="font-size:0.82rem;line-height:1.7;color:#8a9468;margin:0 0 12px">{{ f11.label_pk_rule }}<br/>{{ f11.verify_order }}</p>
      <div class="compare-cols">
        <div v-for="c in f11.columns" :key="c.col" class="compare-col" :class="{ chosen: c.path === f11.chosen_path }">
          <h4>{{ c.col }}</h4>
          <p>{{ c.mechanism }}</p>
          <p class="gate-reason">{{ c.symptom_guard }}</p>
          <p>口令：<code>{{ c.command }}</code>　落点：{{ c.endpoint }}</p>
        </div>
      </div>
      <table class="data" style="margin-top:12px">
        <thead><tr><th>对照栏口令</th><th>含义</th><th>落点</th></tr></thead>
        <tbody>
          <tr v-for="cmd in f11.commands" :key="cmd.口令">
            <td><code>{{ cmd.口令 }}</code></td><td>{{ cmd.含义 }}</td><td>{{ cmd.落点 }}</td>
          </tr>
        </tbody>
      </table>
      <p style="font-size:0.78rem;color:#8a9468;margin:10px 0 0">
        证据：<span v-for="(e,i) in f11.evidence" :key="i" style="display:inline-block;margin-right:10px">· {{ e }}</span>
      </p>
    </div>
    <div class="panel">
      <h3>鞣制工序文书</h3>
      <table class="data">
        <thead><tr><th>步</th><th>工序</th><th>说明</th></tr></thead>
        <tbody>
          <tr v-for="s in steps" :key="s.step">
            <td>{{ s.step }}</td><td>{{ s.name }}</td><td>{{ s.desc }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="panel">
      <h3>鞣剂类型</h3>
      <table class="data">
        <thead><tr><th>代码</th><th>名称</th><th>pH带</th><th>备注</th></tr></thead>
        <tbody>
          <tr v-for="t in tannins" :key="t.code">
            <td>{{ t.code }}</td><td>{{ t.name }}</td><td>{{ t.ph_range }}</td><td>{{ t.note }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="panel">
      <h3>术语摘编</h3>
      <div class="glossary-list">
        <div v-for="g in glossary" :key="g.term" style="margin-bottom:8px">
          <strong style="color:#c4a574">{{ g.term }}</strong>：{{ g.defn }}
        </div>
      </div>
    </div>
  </div>
  `,
};