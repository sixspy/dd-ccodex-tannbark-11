/* tannbark-11 · 等级页（报告页起手后再核本页）。
 * 乙症状分栏守此页：不得把「无报告」刷成可贴假绿。
 * 所有「可贴 / 绿色 / 按钮可用」只取自服务端 /api/grade/board 的
 * can_label 与 gate_reason；前端不依据皮级提示、批次状态自行推算。
 * 甲口径落库由后端事务闸保证：即使绕过按钮直调 API，无报告也不增正式行。
 */
const ViewGrade = {
  props: { canWrite: Boolean },
  emits: ["msg"],
  data() {
    return { board: [], labels: [], notice: "" };
  },
  async mounted() {
    await this.reload();
  },
  methods: {
    async reload() {
      try {
        const [b, l] = await Promise.all([BarkApi.gradeBoard(), BarkApi.gradeLabels()]);
        this.board = b.items || [];
        this.labels = l.items || [];
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
    flash(text) {
      this.notice = text;
      window.setTimeout(() => { this.notice = ""; }, 4500);
    },
    async attach(row) {
      try {
        const r = await BarkApi.gradeAttach({ report_no: row.report_no });
        this.flash("正式等级签已贴：主键 " + r.item.report_no + "（等级 " + r.item.grade_level +
          "），争用键「报告贴签锁」裁决通过");
        await this.reload();
      } catch (e) {
        // 400（报告未出/重复贴/锁占用）等业务拒绝由父级顶栏红字展示
        this.$emit("msg", e.message);
        await this.reload();
      }
    },
    tagClass(row) {
      if (row.gate === "LABELED") return "ok";
      if (row.can_label) return "wait";
      return "bad";
    },
    stateText(row) {
      if (row.gate === "LABELED") return "已贴正式签";
      if (row.can_label) return "可贴（闸已过）";
      if (row.gate === "OK") return "可贴";
      return "禁贴";
    },
  },
  template: `
  <div>
    <div class="panel">
      <h3>正式等级签 · 贴签闸口（tannbark-11）</h3>
      <p style="font-size:0.85rem;line-height:1.7;color:#c4a574;margin:0">
        主链路：<strong>色牢度报告未出禁贴正式等级签</strong>。
        落库口径择<strong>甲</strong>：报告齐套闸与正式等级签写入同一数据库事务，失败正式区不增行；
        等级签主键＝已出报告号，禁预贴。并发贴签由争用键
        <span class="tag wait">报告贴签锁</span> 互斥，双请求恰一成。
      </p>
      <div v-if="notice" class="flash-ok" style="margin-top:10px">{{ notice }}</div>
    </div>

    <div class="panel">
      <h3>等级页看板 · 闸口真值（防假绿）</h3>
      <table class="data">
        <thead><tr>
          <th>成革批次</th><th>报告号（＝签主键）</th><th>报告状态</th><th>齐套</th>
          <th>结论等级</th><th>闸口判定</th><th>正式签</th><th>贴签操作</th>
        </tr></thead>
        <tbody>
          <tr v-for="row in board" :key="(row.report_no || ('BATCH-' + row.batch_id))">
            <td>{{ row.batch_code }}</td>
            <td>{{ row.report_no || '—（无报告）' }}</td>
            <td><span class="tag" :class="row.report_status==='已出' ? 'ok' : 'wait'">{{ row.report_status || '无报告' }}</span></td>
            <td>{{ row.complete === 1 ? '齐套' : (row.report_no ? '未齐套' : '—') }}</td>
            <td>{{ row.concluded_grade || '—' }}</td>
            <td style="min-width:220px">
              <span class="tag" :class="tagClass(row)">{{ stateText(row) }}</span>
              <div class="gate-reason">{{ row.gate_reason }}</div>
            </td>
            <td>
              <span v-if="row.label" class="tag ok">{{ row.label.grade_level }} 级 · {{ row.label.attached_by }}</span>
              <span v-else class="tag bad">正式区无签</span>
            </td>
            <td style="white-space:nowrap">
              <button class="btn"
                      :disabled="!canWrite || !row.can_label"
                      :title="row.can_label ? '报告齐套闸已过，点击贴正式等级签' : row.gate_reason"
                      @click="attach(row)">贴正式等级签</button>
            </td>
          </tr>
          <tr v-if="!board.length"><td colspan="8" style="text-align:center;color:#8a9468">暂无已结批批次</td></tr>
        </tbody>
      </table>
      <p class="gate-note">
        按钮置灰与红/绿标签完全由服务端 <code>can_label</code> 决定；
        无报告、草稿未签发、齐套未过、已贴签四种情形均不可再贴。
        本页不读取皮级提示等旧线索推算可贴性，杜绝「把无报告刷成可贴假绿」。
      </p>
      <button class="btn btn-ghost" style="margin-top:8px" @click="reload">刷新看板</button>
    </div>

    <div class="panel">
      <h3>正式等级签台账（正式区 grade_labels）</h3>
      <table class="data">
        <thead><tr>
          <th>主键=报告号</th><th>批次</th><th>正式等级</th><th>签态</th>
          <th>贴签人</th><th>贴签时间</th><th>争用键</th><th>备注</th>
        </tr></thead>
        <tbody>
          <tr v-for="l in labels" :key="l.report_no">
            <td><strong style="color:#5a8f6a">{{ l.report_no }}</strong></td>
            <td>{{ l.batch_code }}</td>
            <td><span class="tag ok">{{ l.grade_level }} 级</span></td>
            <td>{{ l.label_state }}</td>
            <td>{{ l.attached_by }}</td>
            <td>{{ l.attached_at }}</td>
            <td><span class="tag wait">{{ l.lock_key }}</span></td>
            <td>{{ l.note || '—' }}</td>
          </tr>
          <tr v-if="!labels.length"><td colspan="8" style="text-align:center;color:#8a9468">
            正式区尚无等级签——没有已出齐套报告时，这里必须为空
          </td></tr>
        </tbody>
      </table>
    </div>
  </div>
  `,
};
