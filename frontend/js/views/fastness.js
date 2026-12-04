/* tannbark-11 · 色牢度报告页（页序起手页：报告页 → 等级页）。
 * 报告端齐套闸：六项必测项齐全且逐项达标才能「签发」；
 * 未签发报告在等级页一律红态，后端 /api/grade/labels 同事务拦截。
 */
const ViewFastness = {
  props: { canWrite: Boolean },
  emits: ["msg"],
  data() {
    return {
      reports: [],
      catalog: null,
      batches: [],
      detail: null,
      notice: "",
      form: {
        report_no: "FR-" + new Date().toISOString().slice(0, 10).replace(/-/g, "") + "-" +
          Math.floor(100 + Math.random() * 900),
        batch_id: null,
        sample_no: "",
        color_code: "CL-INDIGO-01",
      },
      itemForm: { report_no: "", item_code: "CF-RUB-DRY", grade_value: 4.0 },
    };
  },
  computed: {
    standards() {
      return (this.catalog && this.catalog.standards) || [];
    },
    colors() {
      return (this.catalog && this.catalog.colors) || [];
    },
    closedBatches() {
      return (this.batches || []).filter((b) => (b.status || "").includes("结批"));
    },
    draftReports() {
      return this.reports.filter((r) => r.status === "草稿");
    },
    itemMap() {
      const m = {};
      ((this.detail && this.detail.items) || []).forEach((i) => { m[i.item_code] = i; });
      return m;
    },
  },
  async mounted() {
    await this.reload();
  },
  methods: {
    async reload() {
      try {
        const [r, c, b] = await Promise.all([
          BarkApi.fastnessReports(),
          BarkApi.colorLib(),
          BarkApi.batches(),
        ]);
        this.reports = r.items || [];
        this.catalog = c;
        this.batches = b.items || [];
        if (!this.form.batch_id && this.closedBatches.length) {
          this.form.batch_id = this.closedBatches[0].id;
        }
        if (!this.itemForm.report_no && this.draftReports.length) {
          this.itemForm.report_no = this.draftReports[0].report_no;
        }
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
    flash(text) {
      this.notice = text;
      window.setTimeout(() => { this.notice = ""; }, 4000);
    },
    async createReport() {
      try {
        const body = {
          report_no: this.form.report_no.trim(),
          batch_id: Number(this.form.batch_id),
          sample_no: this.form.sample_no.trim(),
          color_code: this.form.color_code,
          note: "报告页新建",
        };
        if (!body.report_no || !body.sample_no) {
          this.$emit("msg", "报告号与样号不能为空");
          return;
        }
        await BarkApi.fastnessReportCreate(body);
        this.flash("色牢度报告已建为草稿：" + body.report_no + "，请逐项录入色牢度检测");
        this.itemForm.report_no = body.report_no;
        this.form.report_no = "FR-" + new Date().toISOString().slice(0, 10).replace(/-/g, "") + "-" +
          Math.floor(100 + Math.random() * 900);
        this.form.sample_no = "";
        await this.reload();
        await this.loadDetail(body.report_no);
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
    async addItem() {
      if (!this.itemForm.report_no) {
        this.$emit("msg", "请先选择一份草稿报告");
        return;
      }
      try {
        await BarkApi.fastnessItemAdd(this.itemForm.report_no, {
          item_code: this.itemForm.item_code,
          grade_value: Number(this.itemForm.grade_value),
        });
        this.flash("检测项已录入/更新：" + this.itemForm.item_code);
        await this.reload();
        await this.loadDetail(this.itemForm.report_no);
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
    async issue(no) {
      try {
        const r = await BarkApi.fastnessIssue(no, {});
        this.flash("报告齐套闸通过，" + no + " 已签发（结论 " + (r.item.concluded_grade || "") + " 级），可到等级页贴正式等级签");
        await this.reload();
        if (this.detail && this.detail.item.report_no === no) await this.loadDetail(no);
      } catch (e) {
        this.$emit("msg", e.message);
        if (this.detail && this.detail.item.report_no === no) await this.loadDetail(no);
      }
    },
    async loadDetail(no) {
      try {
        this.detail = await BarkApi.fastnessReportDetail(no);
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
    gradeClass(code) {
      const it = this.itemMap[code];
      if (!it) return "bad";
      return it.pass_flag ? "ok" : "bad";
    },
    fmtFail(f) {
      return `${f.code} ${f.grade}级低于达标线${f.min_grade}级`;
    },
  },
  template: `
  <div>
    <div class="panel">
      <h3>色牢度报告 · 报告齐套闸（tannbark-11）</h3>
      <p style="font-size:0.85rem;line-height:1.7;color:#c4a574;margin:0">
        主链路：<strong>色牢度报告未出禁贴正式等级签</strong>。
        一份报告须齐套录入色库六项必测项（耐摩擦干/湿、耐水洗、耐汗渍酸/碱、耐光）且逐项达标，
        经口令 <span class="tag wait">FASTNESS_GATE</span> 签发为「已出」后，
        等级签服务才允许在同一事务内写入正式等级签（主键＝报告号）。
      </p>
      <div v-if="notice" class="flash-ok" style="margin-top:10px">{{ notice }}</div>
    </div>

    <div class="panel">
      <h3>色牢度报告台账</h3>
      <table class="data">
        <thead><tr>
          <th>报告号（=等级签主键）</th><th>鞣制批次</th><th>样号</th><th>色号</th>
          <th>检测项</th><th>结论等级</th><th>状态</th><th>齐套</th><th>操作</th>
        </tr></thead>
        <tbody>
          <tr v-for="r in reports" :key="r.report_no">
            <td><strong style="color:#c4a574">{{ r.report_no }}</strong></td>
            <td>{{ r.batch_code }}</td>
            <td>{{ r.sample_no }}</td>
            <td>{{ r.color_code || '—' }}</td>
            <td>{{ r.item_count }}/6</td>
            <td>{{ r.concluded_grade || '—' }}</td>
            <td><span class="tag" :class="r.status==='已出' ? 'ok' : 'wait'">{{ r.status }}</span></td>
            <td><span class="tag" :class="r.complete ? 'ok' : 'bad'">{{ r.complete ? '齐套' : '未齐套' }}</span></td>
            <td style="white-space:nowrap">
              <button class="btn btn-ghost" style="padding:4px 10px" @click="loadDetail(r.report_no)">齐套明细</button>
              <button v-if="canWrite && r.status==='草稿'" class="btn" style="padding:4px 10px;margin-left:6px"
                      @click="issue(r.report_no)">签发</button>
            </td>
          </tr>
          <tr v-if="!reports.length"><td colspan="9" style="text-align:center;color:#8a9468">暂无色牢度报告，请在下方新建</td></tr>
        </tbody>
      </table>
    </div>

    <div class="panel" v-if="detail">
      <h3>齐套明细 · {{ detail.item.report_no }}（{{ detail.item.status }}）</h3>
      <table class="data">
        <thead><tr><th>项目代码</th><th>项目</th><th>方法</th><th>达标线</th><th>录入评级</th><th>判定</th></tr></thead>
        <tbody>
          <tr v-for="s in standards" :key="s.code">
            <td>{{ s.code }}</td>
            <td>{{ s.name }}</td>
            <td>{{ s.method }}</td>
            <td>≥ {{ s.min_grade }} 级</td>
            <td>{{ itemMap[s.code] ? itemMap[s.code].grade_value : '—' }}</td>
            <td>
              <span v-if="!itemMap[s.code]" class="tag bad">缺项</span>
              <span v-else class="tag" :class="gradeClass(s.code)">{{ itemMap[s.code].pass_flag ? '达标' : '不达标' }}</span>
            </td>
          </tr>
        </tbody>
      </table>
      <p style="font-size:0.82rem;color:#e8dcc8;line-height:1.7;margin:10px 0 0">
        齐套评定：已录 {{ detail.evaluation.recorded_count }}/{{ detail.evaluation.required_count }} 项；
        <span v-if="detail.evaluation.missing.length" style="color:#b85c4a">缺项 {{ detail.evaluation.missing.join('、') }}；</span>
        <span v-if="detail.evaluation.failed.length" style="color:#b85c4a">
          不达标 {{ detail.evaluation.failed.map((f) => fmtFail(f)).join('、') }}；</span>
        <span v-if="detail.evaluation.complete" style="color:#5a8f6a">六项齐套且达标，结论 {{ detail.evaluation.concluded_grade }} 级，可签发。</span>
      </p>
      <button v-if="canWrite && detail.item.status==='草稿'" class="btn" style="margin-top:10px"
              @click="issue(detail.item.report_no)">通过齐套闸并签发</button>
    </div>

    <div class="panel" v-if="canWrite">
      <h3>新建色牢度报告</h3>
      <div class="row">
        <label>报告号<input v-model="form.report_no" placeholder="FR-YYYYMMDD-xxx"/></label>
        <label>鞣制批次<select v-model="form.batch_id">
          <option :value="null">已结批批次</option>
          <option v-for="b in closedBatches" :key="b.id" :value="b.id">{{ b.batch_code }}（{{ b.status }}）</option>
        </select></label>
        <label>样号<input v-model="form.sample_no" placeholder="如 SMP-F11"/></label>
        <label>色号<select v-model="form.color_code">
          <option v-for="c in colors" :key="c.code" :value="c.code">{{ c.code }} {{ c.name }}</option>
        </select></label>
        <button class="btn" @click="createReport">建草稿报告</button>
      </div>
    </div>

    <div class="panel" v-if="canWrite">
      <h3>录入色牢度检测项（草稿报告）</h3>
      <div class="row">
        <label>草稿报告<select v-model="itemForm.report_no">
          <option value="">选择草稿报告</option>
          <option v-for="r in draftReports" :key="r.report_no" :value="r.report_no">{{ r.report_no }}（{{ r.batch_code }}）</option>
        </select></label>
        <label>检测项目<select v-model="itemForm.item_code">
          <option v-for="s in standards" :key="s.code" :value="s.code">{{ s.code }} · {{ s.name }}（线≥{{ s.min_grade }}）</option>
        </select></label>
        <label>评级(1–5)<input type="number" step="0.5" min="1" max="5" v-model.number="itemForm.grade_value"/></label>
        <button class="btn" @click="addItem">录入/更新项</button>
      </div>
      <p style="font-size:0.78rem;color:#8a9468;margin:6px 0 0">同一项目重复录入按最新读数覆盖；报告签发后检测项锁定。</p>
    </div>
  </div>
  `,
};
