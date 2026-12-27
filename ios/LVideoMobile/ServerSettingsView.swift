import SwiftUI

struct ServerSettingsView: View {
    @ObservedObject var store: LibraryStore
    @Environment(\.presentationMode) private var presentationMode
    @State private var address: String
    @State private var errorMessage: String?

    init(store: LibraryStore) {
        _store = ObservedObject(wrappedValue: store)
        _address = State(initialValue: store.serverURLString)
    }

    var body: some View {
        NavigationView {
            Form {
                Section(
                    header: Text("L-VIDEO 服务器地址"),
                    footer: Text("默认地址为 \(APIClient.defaultServer)。修改后会自动重新读取媒体库。")
                ) {
                    TextField("http://192.168.5.221:18888/", text: $address)
                        .keyboardType(.URL)
                        .autocapitalization(.none)
                        .disableAutocorrection(true)
                    if let error = errorMessage {
                        Text(error)
                            .font(.footnote)
                            .foregroundColor(.red)
                    }
                }
                Section {
                    Button("恢复默认地址") {
                        address = APIClient.defaultServer
                        errorMessage = nil
                    }
                }
                Section(header: Text("当前地址")) {
                    Text(store.serverURLString)
                        .font(.footnote)
                        .foregroundColor(.secondary)
                }
            }
            .navigationTitle("服务器")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .navigationBarLeading) {
                    Button("取消") {
                        presentationMode.wrappedValue.dismiss()
                    }
                }
                ToolbarItem(placement: .navigationBarTrailing) {
                    Button("保存") {
                        save()
                    }
                    .fontWeight(.semibold)
                }
            }
        }
        .navigationViewStyle(StackNavigationViewStyle())
    }

    private func save() {
        guard let url = APIClient.normalizeServerURL(address) else {
            errorMessage = "请输入 http:// 或 https:// 开头、包含服务器地址的有效 URL。"
            return
        }
        store.updateServerURL(url)
        presentationMode.wrappedValue.dismiss()
    }
}
