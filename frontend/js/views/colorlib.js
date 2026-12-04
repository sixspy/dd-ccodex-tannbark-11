/* tannbark-11 · 色库页：色牢度标准库 / 评级带 / 色卡。
 * 报告齐套闸的六项必测项与达标线以此为唯一口径来源。
 */
const ViewColorLib = {
  emits: ["msg"],
  data() {
    return { lib: null };
  },
  async mounted() {
    try {
      this.lib = await BarkApi.colorLib();
    } catch (e) {
      this.$emit("msg", e.message);
    }
  },
  template: `
  <div>
    <div class="panel">
      <h3>色库 · 色牢度标准（tannbark-11）</h3>
      <p style="font-size:0.85rem;line-height:1.7;color:#c4a574;margin:0">
        报告齐套闸以本库六项 <strong>必测</strong> 色牢度项为准：逐项录入评级（1–5，可半级），
        每项须达到达标线，缺项或不达标均不得签发报告；报告结论等级取六项最低评级。
        争用键：<span class="tag wait">{{ lib && lib.lock_key }}</span>
      </p>
    </div>

    <div class="panel">
      <h3>色牢度项目标准（standards）</h3>
      <table class="data">
        <thead><tr><th>代码</th><th>项目</th><th>方法</th><th>达标线</th><th>必测</th><th>说明</th></tr></thead>
        <tbody>
          <tr v-for="s in (lib ? lib.standards : [])" :key="s.code">
            <td><strong style="color:#c4a574">{{ s.code }}</strong></td>
            <td>{{ s.name }}</td>
            <td>{{ s.method }}</td>
            <td>≥ {{ s.min_grade }} 级</td>
            <td><span class="tag ok">{{ s.required ? '是' : '否' }}</span></td>
            <td>{{ s.note }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="panel">
      <h3>评级带（grade bands）</h3>
      <table class="data">
        <thead><tr><th>等级</th><th>名称</th><th>含义</th></tr></thead>
        <tbody>
          <tr v-for="g in (lib ? lib.grade_bands : [])" :key="g.grade">
            <td><span class="tag" :class="Number(g.grade[0]) <= 2 ? 'bad' : 'ok'">{{ g.label }}</span></td>
            <td>{{ g.label }}</td>
            <td>{{ g.desc }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="panel">
      <h3>色卡（color cards）</h3>
      <table class="data">
        <thead><tr><th>色号</th><th>色名</th><th>皮种</th><th>用途</th><th>色牢度要求</th><th>备注</th></tr></thead>
        <tbody>
          <tr v-for="c in (lib ? lib.colors : [])" :key="c.code">
            <td><strong style="color:#c4a574">{{ c.code }}</strong></td>
            <td>{{ c.name }}</td>
            <td>{{ c.species }}</td>
            <td>{{ c.use }}</td>
            <td>{{ c.fastness_req }}</td>
            <td>{{ c.note }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
  `,
};
