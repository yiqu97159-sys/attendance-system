import streamlit as st
import pandas as pd

# 设置网页标题和图标
st.set_page_config(page_title="智能考勤核算系统", page_icon="📊", layout="wide")
st.title("📊 智能考勤自动核算系统")
st.markdown("请上传对应的考勤数据表，系统将自动计算【最终实际出勤天数】。")

# 侧边栏：设置规则
with st.sidebar:
    st.header("⚙️ 核算规则设置")
    st.info("当前规则：\n1. 考勤表有完整上下班打卡 = 1天\n2. 补卡通过 = +1天\n3. 全天请假 = -1天\n4. 短时请假/调休 = 不扣出勤天数")
    target_month = st.text_input("输入核算月份 (如: 2026-11)", "2026-11")

# 创建四个上传组件
col1, col2 = st.columns(2)
with col1:
    st.subheader("📄 基础数据")
    att_file = st.file_uploader("1. 上传考勤报表 (必填)", type=['xlsx'])
    makeup_file = st.file_uploader("2. 上传补卡申请", type=['xlsx'])
with col2:
    st.subheader("📄 审批数据")
    leave_file = st.file_uploader("3. 上传请假单", type=['xlsx'])
    overtime_file = st.file_uploader("4. 上传加班单 (可选)", type=['xlsx'])

if st.button("🚀 开始一键核算", type="primary"):
    if att_file is None:
        st.warning("⚠️ 请至少上传【考勤报表】！")
    else:
        with st.spinner('正在疯狂核算数据中...'):
            # 1. 读取考勤表
            df_att = pd.read_excel(att_file, header=2) # 假设表头在第3行
            att_cols = df_att.columns[6:] # 打卡记录从第7列开始
            
            # 计算完整打卡天数 (包含换行符视为两次打卡)
            def count_full_days(row):
                days = 0
                for col in att_cols:
                    val = str(row[col])
                    if val != 'nan' and '\n' in val:
                        days += 1
                return days
            
            df_att['基础出勤天数'] = df_att.apply(count_full_days, axis=1)
            # 只保留有姓名的行
            df_result = df_att[['姓名', '基础出勤天数']].dropna(subset=['姓名']).copy()
            df_result['补卡增加天数'] = 0
            df_result['请假扣减天数'] = 0

            # 2. 处理补卡表
            if makeup_file:
                df_makeup = pd.read_excel(makeup_file)
                if '审批结果' in df_makeup.columns and '发起人姓名' in df_makeup.columns:
                    # 过滤：审批同意，且在指定月份
                    valid_makeup = df_makeup[
                        (df_makeup['审批结果'].isin(['同意', '完成', '通过'])) & 
                        (df_makeup['补卡时间'].astype(str).str.contains(target_month))
                    ]
                    makeup_counts = valid_makeup['发起人姓名'].value_counts()
                    # 将补卡次数合并到主表中
                    df_result['补卡增加天数'] = df_result['姓名'].map(makeup_counts).fillna(0)

            # 3. 处理请假表
            if leave_file:
                df_leave = pd.read_excel(leave_file)
                if '审批结果' in df_leave.columns and '发起人姓名' in df_leave.columns:
                    # 过滤：审批同意，且在指定月份
                    valid_leave = df_leave[
                        (df_leave['审批结果'].isin(['同意', '完成', '通过'])) & 
                        (df_leave['开始时间'].astype(str).str.contains(target_month))
                    ].copy()
                    
                    # 判断时长：包含"天"且>=1的扣除，小时/半天不扣
                    def calc_leave(val):
                        val_str = str(val)
                        if '天' in val_str:
                            try:
                                num = float(val_str.replace('天', ''))
                                return num if num >= 1 else 0
                            except: return 0
                        return 0
                    
                    valid_leave['扣减天数'] = valid_leave['时长'].apply(calc_leave)
                    leave_counts = valid_leave.groupby('发起人姓名')['扣减天数'].sum()
                    df_result['请假扣减天数'] = df_result['姓名'].map(leave_counts).fillna(0)

            # 4. 计算最终结果
            df_result['最终实际出勤天数'] = df_result['基础出勤天数'] + df_result['补卡增加天数'] - df_result['请假扣减天数']
            # 防止出现负数
            df_result['最终实际出勤天数'] = df_result['最终实际出勤天数'].apply(lambda x: max(0, x))
            
            # 重新排列列
            final_cols = ['姓名', '基础出勤天数', '补卡增加天数', '请假扣减天数', '最终实际出勤天数']
            df_result = df_result[final_cols]
            df_result.fillna(0, inplace=True)

            st.success("✅ 核算完成！请核对下方数据并下载。")
            
            # 在网页上展示前20行
            st.dataframe(df_result, use_container_width=True)

            # 将结果转换为 CSV 供下载
            csv = df_result.to_csv(index=False).encode('utf-8-sig')
            st.download_button(
                label="📥 下载完整核算结果 (CSV)",
                data=csv,
                file_name=f'考勤核算结果_{target_month}.csv',
                mime='text/csv',
            )